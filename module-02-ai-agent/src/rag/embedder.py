"""
文本向量化服务

支持 OpenAI text-embedding-3-large 和本地 BGE-M3 两种模式。
批量向量化 + 异步客户端，支持 256/512/1024 维度输出。
"""

from typing import Optional

from openai import AsyncOpenAI

from common.config import get_settings


class Embedder:
    """
    文本向量化封装

    用法:
        embedder = Embedder()
        vectors = await embedder.embed(["文本1", "文本2"])
        # vectors.shape = (2, 1024)
    """

    def __init__(
        self,
        model: str = "",
        dimensions: int = 1024,
        batch_size: int = 100,
    ):
        settings = get_settings()
        self.model = model or "text-embedding-3-large"
        self.dimensions = dimensions  # OpenAI 支持 256/512/1024/3072
        self.batch_size = batch_size
        self._client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """
        批量向量化

        Args:
            texts: 待向量化的文本列表

        Returns:
            向量列表，每个向量为 float 列表
        """
        if not texts:
            return []

        all_embeddings = []

        for i in range(0, len(texts), self.batch_size):
            batch = texts[i:i + self.batch_size]
            response = await self._client.embeddings.create(
                model=self.model,
                input=batch,
                dimensions=self.dimensions,
            )
            all_embeddings.extend([item.embedding for item in response.data])

        return all_embeddings

    async def embed_single(self, text: str) -> list[float]:
        """单文本向量化"""
        embeddings = await self.embed([text])
        return embeddings[0] if embeddings else []

    async def embed_query(self, query: str) -> list[float]:
        """查询文本向量化 (与文档使用同一模型)"""
        return await self.embed_single(query)
