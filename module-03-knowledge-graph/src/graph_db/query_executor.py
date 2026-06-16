"""
Neo4j 查询执行器

提供参数化的 Cypher 查询执行，管理事务和连接。
所有查询通过此模块执行，禁止在业务代码中写裸 Cypher。
"""

from typing import Any, Optional

from pydantic import BaseModel

from common.logger import logger
from common.utils.db_connectors import get_neo4j_driver
from common.utils.metrics import kg_query_duration_seconds, kg_query_total


class KGQueryResult(BaseModel):
    """KG 查询结果"""
    records: list[dict]
    summary: dict
    duration_ms: float = 0.0


class KGQueryExecutor:
    """
    知识图谱查询执行器

    用法:
        executor = KGQueryExecutor()
        result = await executor.query(
            "MATCH (s:Store {store_id: $store_id}) RETURN s",
            {"store_id": "S001"},
        )
        result = await executor.query_read_only("MATCH ...", params)
    """

    def __init__(self):
        self._driver = None

    @property
    def driver(self):
        if self._driver is None:
            self._driver = get_neo4j_driver()
        return self._driver

    async def query(
        self,
        cypher: str,
        params: Optional[dict] = None,
        database: str = "neo4j",
    ) -> KGQueryResult:
        """
        执行 Cypher 查询 (读写)

        Args:
            cypher: Cypher 查询语句 (使用 $param 参数化)
            params: 参数字典
            database: 数据库名

        Returns:
            KGQueryResult
        """
        import time
        start = time.time()

        params = params or {}
        kg_query_total.labels(query_type="read_write").inc()

        async with self.driver.session(database=database) as session:
            result = await session.run(cypher, params)
            records = [dict(record) for record in await result.data()]

            summary = {
                "counters": str(result.consume().counters),
            }

        elapsed_ms = (time.time() - start) * 1000
        kg_query_duration_seconds.labels(query_type="read_write").observe(elapsed_ms / 1000)

        logger.debug(f"Cypher 查询完成: {len(records)} 条记录, {elapsed_ms:.1f}ms")

        return KGQueryResult(
            records=records,
            summary=summary,
            duration_ms=round(elapsed_ms, 1),
        )

    async def query_read_only(
        self,
        cypher: str,
        params: Optional[dict] = None,
        database: str = "neo4j",
    ) -> KGQueryResult:
        """
        执行只读 Cypher 查询

        使用 read transaction 提升并发性能。
        """
        import time
        start = time.time()

        params = params or {}
        kg_query_total.labels(query_type="read_only").inc()

        async with self.driver.session(database=database) as session:
            result = await session.execute_read(
                lambda tx: tx.run(cypher, params).data()
            )

        elapsed_ms = (time.time() - start) * 1000
        kg_query_duration_seconds.labels(query_type="read_only").observe(elapsed_ms / 1000)

        records = [dict(r) for r in result]

        return KGQueryResult(
            records=records,
            summary={},
            duration_ms=round(elapsed_ms, 1),
        )

    # ── 场景专用查询方法 ──

    async def query_price_elasticity(
        self,
        region: str,
        product_category: str,
        lookback_months: int = 12,
    ) -> KGQueryResult:
        """
        查询价格弹性数据 (场景1/3)

        查询指定区域/品类的价格弹性历史记录。
        """
        cypher = """
            MATCH (pe:PriceElasticity)
            WHERE pe.region_code = $region
              AND pe.product_category = $category
              AND pe.period_month >= date().subMonths($lookback_months)
            RETURN pe
            ORDER BY pe.period_month DESC
            LIMIT 12
        """
        return await self.query_read_only(cypher, {
            "region": region,
            "category": product_category,
            "lookback_months": lookback_months,
        })

    async def query_similar_diagnosis_cases(
        self,
        store_id: str,
        top_k: int = 5,
    ) -> KGQueryResult:
        """
        查询相似诊断案例 (场景2)

        基于门店特征向量 (五维度评分) 的余弦相似度匹配。
        注: 图数据库中计算相似度，返回最相似的 K 个案例。
        """
        cypher = """
            // 1. 获取当前门店最近的诊断
            MATCH (dc:DiagnosisCase {store_id: $store_id})
            WITH dc
            ORDER BY dc.confirmed_date DESC
            LIMIT 1

            // 2. 查找其他门店的相似案例
            MATCH (other:DiagnosisCase)
            WHERE other.store_id <> $store_id

            // 3. 计算维度相似度 (简化: 欧几里得距离)
            WITH other,
                 sqrt(
                     (dc.health_score - other.health_score)^2
                 ) AS distance
            ORDER BY distance ASC
            LIMIT $top_k

            RETURN other,
                   other.issues AS issues,
                   other.suggestions AS suggestions,
                   ROUND(1.0 / (1.0 + distance), 3) AS similarity_score
        """
        return await self.query_read_only(cypher, {
            "store_id": store_id,
            "top_k": top_k,
        })

    async def query_competitor_network(
        self,
        brand: str,
        region: str,
    ) -> KGQueryResult:
        """
        查询竞品关系网络 (场景1)

        查询指定品牌在区域的竞争关系、竞品密度。
        """
        cypher = """
            // 查找竞品品牌节点
            MATCH (b:Brand {brand_name: $brand})

            // 查找区域内的竞品门店
            MATCH (cs:CompetitorStore)-[:BELONGS_TO]->(b)
            WHERE cs.region_code = $region

            // 查找附近的我方门店 (5km 内)
            MATCH (s:Store {region_code: $region})
            WHERE point.distance(
                point({latitude: cs.latitude, longitude: cs.longitude}),
                point({latitude: s.latitude, longitude: s.longitude})
            ) < 5000

            RETURN b.brand_name AS brand_name,
                   cs.store_name AS competitor_store,
                   cs.latitude AS lat, cs.longitude AS lon,
                   s.store_name AS our_store,
                   s.store_id AS our_store_id,
                   point.distance(
                       point({latitude: cs.latitude, longitude: cs.longitude}),
                       point({latitude: s.latitude, longitude: s.longitude})
                   ) / 1000.0 AS distance_km
            ORDER BY distance_km ASC
            LIMIT 20
        """
        return await self.query_read_only(cypher, {
            "brand": brand,
            "region": region,
        })

    async def query_historical_diagnoses(
        self,
        store_id: str,
        limit: int = 10,
    ) -> KGQueryResult:
        """
        查询某门店的历史诊断案例

        用于追踪门店健康度变化趋势。
        """
        cypher = """
            MATCH (dc:DiagnosisCase {store_id: $store_id})
            RETURN dc
            ORDER BY dc.confirmed_date DESC
            LIMIT $limit
        """
        return await self.query_read_only(cypher, {
            "store_id": store_id,
            "limit": limit,
        })
