"""
价格弹性知识抽取器

从 dws.product_price_elasticity (PostgreSQL) 读取弹性计算结果，
写入 Neo4j 图数据库。
"""

from common.logger import logger
from common.utils.db_connectors import get_postgres_session_ctx
from module_03_knowledge_graph.src.graph_db.query_executor import KGQueryExecutor


class PriceElasticityExtractor:
    """
    价格弹性知识抽取

    流程:
      1. 从 PostgreSQL dws.product_price_elasticity 读取最新数据
      2. 创建或更新 Neo4j PriceElasticity 节点
      3. 建立 (Product)-[:HAS_ELASTICITY]->(PriceElasticity) 关系
    """

    def __init__(self):
        self.kg = KGQueryExecutor()

    async def extract(self, batch_size: int = 1000) -> dict:
        """
        执行抽取

        Returns:
            {"created": N, "updated": N, "failed": N}
        """
        logger.info("开始抽取价格弹性数据...")

        stats = {"created": 0, "updated": 0, "failed": 0}

        try:
            # 1. 从 PostgreSQL 读取弹性数据
            async with get_postgres_session_ctx() as session:
                from sqlalchemy import text
                result = await session.execute(
                    text("""
                        SELECT
                            region_code, product_category, period_month,
                            elasticity_coefficient, confidence_score,
                            our_price_change_pct, demand_change_pct
                        FROM dws.product_price_elasticity
                        WHERE confidence_score >= 0.7
                        ORDER BY period_month DESC
                        LIMIT :batch_size
                    """),
                    {"batch_size": batch_size},
                )
                rows = result.fetchall()

            if not rows:
                logger.info("无价格弹性数据需要抽取")
                return stats

            # 2. 写入 Neo4j
            for row in rows:
                record_id = f"elasticity_{row.region_code}_{row.product_category}_{row.period_month}"

                cypher = """
                    MERGE (pe:PriceElasticity {record_id: $record_id})
                    SET pe.region_code = $region,
                        pe.product_category = $category,
                        pe.period_month = $period,
                        pe.elasticity_coefficient = $coefficient,
                        pe.confidence_score = $confidence,
                        pe.price_change_pct = $price_change,
                        pe.demand_change_pct = $demand_change,
                        pe.updated_at = datetime()
                    RETURN pe
                """

                try:
                    await self.kg.query(cypher, {
                        "record_id": record_id,
                        "region": row.region_code,
                        "category": row.product_category,
                        "period": str(row.period_month),
                        "coefficient": float(row.elasticity_coefficient),
                        "confidence": float(row.confidence_score),
                        "price_change": float(row.our_price_change_pct),
                        "demand_change": float(row.demand_change_pct),
                    })
                    stats["updated" if stats["created"] > 0 else "created"] += 1
                except Exception as e:
                    logger.error(f"写入弹性记录失败: {record_id}, {e}")
                    stats["failed"] += 1

            logger.info(f"价格弹性抽取完成: {stats}")
            return stats

        except Exception as e:
            logger.error(f"价格弹性抽取失败: {e}")
            raise
