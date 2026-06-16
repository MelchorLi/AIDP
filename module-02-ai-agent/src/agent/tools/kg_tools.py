"""
Agent 知识图谱工具集

封装模块3 KG API 调用，供 Agent 在推理时查询知识图谱。
"""

from typing import Any, Optional

import httpx
from pydantic import BaseModel, Field

from common.logger import logger
from module_02_ai_agent.src.agent.tools.data_tools import ToolResult


KG_TOOL_DEFINITIONS = [
    {
        "name": "query_price_elasticity",
        "description": "查询历史价格弹性数据 —— 价格变化对需求的影响系数。|系数|>1 表示富有弹性",
        "parameters": {
            "type": "object",
            "properties": {
                "region": {"type": "string", "description": "区域编码"},
                "product_category": {"type": "string", "description": "商品品类"},
                "lookback_months": {"type": "integer", "default": 12},
            },
            "required": ["region", "product_category"],
        },
    },
    {
        "name": "query_similar_diagnosis_cases",
        "description": "查询历史类似诊断案例 —— 寻找与当前门店症状相似的历史案例及其解决方案",
        "parameters": {
            "type": "object",
            "properties": {
                "store_id": {"type": "string", "description": "门店ID"},
                "top_k": {"type": "integer", "default": 5},
            },
            "required": ["store_id"],
        },
    },
    {
        "name": "query_competitor_network",
        "description": "查询竞品关系网络 —— 竞品之间的关联、竞争强度、市场份额差距",
        "parameters": {
            "type": "object",
            "properties": {
                "brand": {"type": "string", "description": "品牌名称"},
                "region": {"type": "string", "description": "区域编码"},
            },
            "required": ["brand", "region"],
        },
    },
]


class KGTools:
    """Agent 知识图谱工具集 (调用模块3 KG API)"""

    def __init__(self, kg_base_url: str = ""):
        if not kg_base_url:
            kg_base_url = "http://localhost:8002"
        self.base_url = kg_base_url
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=30.0)
        return self._client

    async def query_price_elasticity(
        self, region: str, product_category: str, lookback_months: int = 12
    ) -> ToolResult:
        """查询历史价格弹性"""
        try:
            client = await self._get_client()
            response = await client.get(
                f"{self.base_url}/api/v1/graph/price-elasticity",
                params={
                    "region": region,
                    "product_category": product_category,
                    "lookback_months": lookback_months,
                },
            )
            response.raise_for_status()
            data = response.json()
            logger.info(f"查询价格弹性: region={region}, category={product_category}")
            return ToolResult(success=True, data=data.get("data"))
        except Exception as e:
            logger.error(f"查询价格弹性失败: {e}")
            return ToolResult(success=False, error=str(e))

    async def query_similar_diagnosis_cases(
        self, store_id: str, top_k: int = 5
    ) -> ToolResult:
        """查询相似历史诊断案例"""
        try:
            client = await self._get_client()
            response = await client.get(
                f"{self.base_url}/api/v1/graph/similar-cases",
                params={"store_id": store_id, "top_k": top_k},
            )
            response.raise_for_status()
            data = response.json()
            logger.info(f"查询相似案例: store={store_id}, top_k={top_k}")
            return ToolResult(success=True, data=data.get("data"))
        except Exception as e:
            return ToolResult(success=False, error=str(e))

    async def query_competitor_network(
        self, brand: str, region: str
    ) -> ToolResult:
        """查询竞品关系网络"""
        try:
            client = await self._get_client()
            response = await client.get(
                f"{self.base_url}/api/v1/graph/competitor-network",
                params={"brand": brand, "region": region},
            )
            response.raise_for_status()
            data = response.json()
            return ToolResult(success=True, data=data.get("data"))
        except Exception as e:
            return ToolResult(success=False, error=str(e))

    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None
