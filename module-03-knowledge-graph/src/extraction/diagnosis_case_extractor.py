"""
诊断案例知识抽取器

当 HITL 审核确认诊断结果后，将案例存储到 Neo4j 知识图谱。
形成 "机构记忆" —— 每个诊断周期 (识别问题 → 采取措施 → 观察结果)
创建一个 DiagnosisCase 节点。
"""

from datetime import datetime
from typing import Any, Optional

from common.logger import logger
from module_03_knowledge_graph.src.graph_db.query_executor import KGQueryExecutor


class DiagnosisCaseExtractor:
    """
    诊断案例抽取器

    存储结构:
        (:DiagnosisCase)-[:DIAGNOSED_FOR]->(:Store)
        (:DiagnosisCase)-[:HAS_ISSUE]->(:Issue)
        (:DiagnosisCase)-[:SUGGESTS]->(:Suggestion)
        (:DiagnosisCase)-[:BENCHMARKED_AGAINST]->(:IndustryBenchmark)
    """

    def __init__(self):
        self.kg = KGQueryExecutor()

    async def extract_case(
        self,
        case_id: str,
        store_id: str,
        health_score: float,
        dimensions: dict[str, float],
        issues: list[dict],
        suggestions: list[str],
        outcome_metrics: Optional[dict] = None,
    ) -> str:
        """
        将确认的诊断案例写入知识图谱

        Args:
            case_id: 案例 ID
            store_id: 门店 ID
            health_score: 健康度评分
            dimensions: 五维度评分
            issues: 诊断问题列表
            suggestions: 改进建议列表
            outcome_metrics: 最终结果指标 (可选，后续回填)

        Returns:
            case_id
        """
        logger.info(f"存储诊断案例: {case_id}, store={store_id}")

        # 1. 创建案例节点
        cypher = """
            MATCH (s:Store {store_id: $store_id})

            CREATE (dc:DiagnosisCase {
                case_id: $case_id,
                store_id: $store_id,
                health_score: $health_score,
                dimensions: $dimensions,
                confirmed_date: $confirmed_date,
                outcome_metrics: $outcome_metrics
            })

            // 关联到门店
            CREATE (dc)-[:DIAGNOSED_FOR]->(s)

            // 创建问题节点
            FOREACH (issue IN $issues |
                CREATE (i:Issue {
                    issue_id: $case_id + '_' + issue.dimension,
                    dimension: issue.dimension,
                    description: issue.description,
                    severity: issue.severity
                })
                CREATE (dc)-[:HAS_ISSUE]->(i)
            )

            // 创建建议节点
            FOREACH (suggestion IN $suggestions |
                CREATE (sg:Suggestion {
                    suggestion_id: $case_id + '_' + toString(id(sg)),
                    text: suggestion
                })
                CREATE (dc)-[:SUGGESTS]->(sg)
            )

            RETURN dc.case_id AS case_id
        """

        await self.kg.query(cypher, {
            "case_id": case_id,
            "store_id": store_id,
            "health_score": health_score,
            "dimensions": str(dimensions),
            "issues": issues,
            "suggestions": suggestions,
            "confirmed_date": datetime.now().isoformat(),
            "outcome_metrics": str(outcome_metrics or {}),
        })

        # 2. 建立相似案例关系 (shared by dimension 维度向量)
        await self._link_similar_cases(case_id, store_id, health_score, dimensions)

        logger.info(f"诊断案例存储完成: {case_id}")
        return case_id

    async def _link_similar_cases(
        self,
        case_id: str,
        store_id: str,
        health_score: float,
        dimensions: dict[str, float],
        top_k: int = 5,
    ) -> None:
        """
        建立 [:SIMILAR_TO] 关系

        查找与其最相似的历史案例并建立关联。
        """
        cypher = """
            MATCH (dc:DiagnosisCase {case_id: $case_id})
            MATCH (other:DiagnosisCase)
            WHERE other.case_id <> $case_id

            // 基于健康度评分的曼哈顿距离
            WITH dc, other,
                 abs(dc.health_score - other.health_score) AS score_diff
            ORDER BY score_diff ASC
            LIMIT $top_k

            CREATE (dc)-[:SIMILAR_TO {
                similarity_score: ROUND(1.0 / (1.0 + score_diff), 3),
                created_at: datetime()
            }]->(other)
        """

        try:
            await self.kg.query(cypher, {
                "case_id": case_id,
                "top_k": top_k,
            })
        except Exception as e:
            logger.warning(f"建立相似案例关系失败: {e}, case={case_id}")
