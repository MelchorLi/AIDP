"""
Milvus 向量存储管理

管理 4 个 Collection:
  - competitor_alerts: 历史告警案例 + 解决方案
  - health_diagnoses: 历史诊断案例 + 专家标注
  - industry_knowledge: 行业报告/基准文档 (chunked)
  - procurement_knowledge: 商品目录/供应商信息 (场景3)
"""

from typing import Optional

from pydantic import BaseModel, Field
from pymilvus import (
    Collection,
    CollectionSchema,
    DataType,
    FieldSchema,
    connections,
    utility,
)

from common.config import get_settings


class VectorDocument(BaseModel):
    """向量文档"""
    doc_id: str
    text: str
    embedding: list[float] = Field(default_factory=list)
    metadata: dict = Field(default_factory=dict)


class MilvusStore:
    """Milvus 向量存储封装"""

    COLLECTIONS = {
        "competitor_alerts": "竞品告警案例库",
        "health_diagnoses": "健康度诊断案例库",
        "industry_knowledge": "行业知识库",
        "procurement_knowledge": "采购知识库",
    }

    def __init__(self, host: str = "", port: int = 19530):
        settings = get_settings()
        self.host = host or settings.milvus_host
        self.port = port or settings.milvus_port
        self._connected = False

    async def connect(self):
        """连接 Milvus"""
        if not self._connected:
            connections.connect(host=self.host, port=self.port)
            self._connected = True

    async def _get_or_create_collection(self, name: str) -> Collection:
        """获取或创建 Collection"""
        await self.connect()

        if utility.has_collection(name):
            return Collection(name)

        # 定义 Schema
        fields = [
            FieldSchema(name="id", dtype=DataType.VARCHAR, is_primary=True, max_length=64),
            FieldSchema(name="text", dtype=DataType.VARCHAR, max_length=65535),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=1024),
            FieldSchema(name="source", dtype=DataType.VARCHAR, max_length=256),
            FieldSchema(name="created_at", dtype=DataType.INT64),
        ]

        schema = CollectionSchema(fields, description=self.COLLECTIONS.get(name, ""))
        collection = Collection(name, schema)

        # 创建索引
        index_params = {
            "metric_type": "COSINE",
            "index_type": "IVF_FLAT",
            "params": {"nlist": 128},
        }
        collection.create_index("embedding", index_params)
        collection.load()

        return collection

    async def insert(self, collection_name: str, docs: list[VectorDocument]) -> int:
        """批量插入文档"""
        collection = await self._get_or_create_collection(collection_name)
        import time

        entities = [
            [doc.doc_id for doc in docs],
            [doc.text for doc in docs],
            [doc.embedding for doc in docs],
            [doc.metadata.get("source", "") for doc in docs],
            [int(time.time()) for _ in docs],
        ]
        result = collection.insert(entities)
        collection.flush()
        return len(docs)

    async def search(
        self,
        collection_name: str,
        query_embedding: list[float],
        top_k: int = 5,
        filter_expr: str = "",
    ) -> list[VectorDocument]:
        """
        向量相似度检索

        Args:
            collection_name: Collection 名称
            query_embedding: 查询向量
            top_k: 返回 Top-K 结果
            filter_expr: 元数据过滤表达式，如 'source == "benchmark_2026"'

        Returns:
            检索结果列表
        """
        collection = await self._get_or_create_collection(collection_name)
        collection.load()

        search_params = {"metric_type": "COSINE", "params": {"nprobe": 10}}
        results = collection.search(
            data=[query_embedding],
            anns_field="embedding",
            param=search_params,
            limit=top_k,
            expr=filter_expr,
            output_fields=["text", "source"],
        )

        docs = []
        for hits in results:
            for hit in hits:
                docs.append(VectorDocument(
                    doc_id=str(hit.id),
                    text=hit.entity.get("text", ""),
                    embedding=[],
                    metadata={
                        "source": hit.entity.get("source", ""),
                        "score": hit.distance,
                    },
                ))

        return docs

    async def delete(self, collection_name: str, doc_ids: list[str]):
        """删除文档"""
        collection = await self._get_or_create_collection(collection_name)
        collection.delete(f'id in {doc_ids}')
        collection.flush()

    async def count(self, collection_name: str) -> int:
        """获取 Collection 文档数"""
        collection = await self._get_or_create_collection(collection_name)
        return collection.num_entities
