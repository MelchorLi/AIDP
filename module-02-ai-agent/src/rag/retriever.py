"""
多阶段检索器

1. Dense Vector Search (Milvus)
2. 元数据过滤 (region/category/time_range)
3. Top-K 结果返回 + 相关性排序
"""

from typing import Optional

from pydantic import BaseModel

from common.logger import logger
from module_02_ai_agent.src.rag.embedder import Embedder
from module_02_ai_agent.src.rag.vector_store import MilvusStore, VectorDocument


class RetrievalResult(BaseModel):
    """检索结果"""
    doc_id: str
    text: str
    score: float
    source: str
    metadata: dict


class MultiStageRetriever:
    """
    多阶段检索器

    用法:
        retriever = MultiStageRetriever()
        results = await retriever.retrieve(
            query="历史价格弹性案例",
            collection="competitor_alerts",
            top_k=5,
            filters={"region": "hangzhou"},
        )
    """

    def __init__(self):
        self.embedder = Embedder()
        self.vector_store = MilvusStore()

    async def retrieve(
        self,
        query: str,
        collection: str,
        top_k: int = 5,
        filters: Optional[dict] = None,
        min_score: float = 0.7,
    ) -> list[RetrievalResult]:
        """
        执行多阶段检索

        Args:
            query: 查询文本
            collection: Collection 名称
            top_k: 返回数量
            filters: 元数据过滤条件
            min_score: 最低相似度阈值

        Returns:
            检索结果列表 (按相似度降序)
        """
        # 阶段1: 查询向量化
        query_embedding = await self.embedder.embed_query(query)

        # 构建 Milvus filter 表达式
        filter_expr = self._build_filter_expr(filters)

        logger.info(
            f"检索: collection={collection}, top_k={top_k}, filter={filter_expr}"
        )

        # 阶段2: 向量检索
        docs = await self.vector_store.search(
            collection_name=collection,
            query_embedding=query_embedding,
            top_k=top_k,
            filter_expr=filter_expr,
        )

        # 阶段3: 分数过滤 + 格式转换
        results = []
        for doc in docs:
            score = doc.metadata.get("score", 0)
            if score < min_score:
                continue
            results.append(RetrievalResult(
                doc_id=doc.doc_id,
                text=doc.text,
                score=score,
                source=doc.metadata.get("source", ""),
                metadata=doc.metadata,
            ))

        logger.info(f"检索完成: {len(results)} 条结果 (min_score={min_score})")
        return results

    def _build_filter_expr(self, filters: Optional[dict]) -> str:
        """构建 Milvus 标量过滤表达式"""
        if not filters:
            return ""

        parts = []
        for key, value in filters.items():
            if isinstance(value, str):
                parts.append(f'{key} == "{value}"')
            elif isinstance(value, list):
                values = ", ".join(f'"{v}"' for v in value)
                parts.append(f"{key} in [{values}]")
            else:
                parts.append(f"{key} == {value}")

        return " and ".join(parts) if parts else ""
