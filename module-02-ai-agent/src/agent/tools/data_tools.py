"""
Agent 数据工具集

封装 Data Pipeline API 调用，供 Agent 在推理时动态调用。
每个 Tool 有明确的输入/输出 Schema (供 LLM function calling)。
"""

from typing import Any, Optional

import httpx
from pydantic import BaseModel, Field

from common.config import get_settings
from common.logger import logger


class ToolResult(BaseModel):
    """工具调用结果"""
    success: bool = True
    data: Any = None
    error: str = ""


# ═══════════════════════════════════════════════
# 工具定义 (用于 LLM function calling)
# ═══════════════════════════════════════════════

TOOL_DEFINITIONS = [
    {
        "name": "get_competitor_pricing",
        "description": "查询竞品品牌在指定区域的当前价格信息，包括价格变化百分比和促销信息",
        "parameters": {
            "type": "object",
            "properties": {
                "brands": {"type": "array", "items": {"type": "string"}, "description": "竞品品牌列表"},
                "region": {"type": "string", "description": "区域编码"},
                "lookback_days": {"type": "integer", "default": 7, "description": "回溯天数"},
            },
            "required": ["brands", "region"],
        },
    },
    {
        "name": "get_competitor_store_changes",
        "description": "查询竞品门店变化 (新开/关闭/迁址) 情况",
        "parameters": {
            "type": "object",
            "properties": {
                "brands": {"type": "array", "items": {"type": "string"}, "description": "竞品品牌列表"},
                "region": {"type": "string", "description": "区域编码"},
                "lookback_days": {"type": "integer", "default": 30},
            },
            "required": ["brands", "region"],
        },
    },
    {
        "name": "get_store_metrics",
        "description": "查询指定门店的经营指标 (收入、订单数、转化率等)",
        "parameters": {
            "type": "object",
            "properties": {
                "store_id": {"type": "string", "description": "门店ID"},
                "period": {"type": "string", "enum": ["7d", "30d", "90d"], "default": "30d"},
            },
            "required": ["store_id"],
        },
    },
    {
        "name": "get_region_benchmarks",
        "description": "查询区域行业基准数据 (坪效、毛利率等)",
        "parameters": {
            "type": "object",
            "properties": {
                "region_code": {"type": "string", "description": "区域编码"},
            },
            "required": ["region_code"],
        },
    },
    {
        "name": "get_competitive_landscape",
        "description": "查询区域竞争态势 (竞品密度、市场份额、平均距离)",
        "parameters": {
            "type": "object",
            "properties": {
                "region": {"type": "string", "description": "区域编码"},
            },
            "required": ["region"],
        },
    },
]


# ═══════════════════════════════════════════════
# 工具实现
# ═══════════════════════════════════════════════

class DataTools:
    """Agent 数据工具集 (调用模块1 Data Pipeline API)"""

    def __init__(self):
        settings = get_settings()
        self.base_url = f"http://localhost:{settings.service_port}"
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=30.0)
        return self._client

    async def get_competitor_pricing(
        self, brands: list[str], region: str, lookback_days: int = 7
    ) -> ToolResult:
        """查询竞品价格"""
        try:
            client = await self._get_client()
            response = await client.get(
                f"{self.base_url}/api/v1/competitor/pricing",
                params={"brands": brands, "region": region, "lookback_days": lookback_days},
            )
            response.raise_for_status()
            data = response.json()
            logger.info(f"获取竞品价格: {len(brands)} 个品牌, region={region}")
            return ToolResult(success=True, data=data.get("data"))
        except Exception as e:
            logger.error(f"获取竞品价格失败: {e}")
            return ToolResult(success=False, error=str(e))

    async def get_competitor_store_changes(
        self, brands: list[str], region: str, lookback_days: int = 30
    ) -> ToolResult:
        """查询竞品门店变化"""
        try:
            client = await self._get_client()
            response = await client.get(
                f"{self.base_url}/api/v1/competitor/store-changes",
                params={"brands": brands, "region": region, "lookback_days": lookback_days},
            )
            response.raise_for_status()
            data = response.json()
            return ToolResult(success=True, data=data.get("data"))
        except Exception as e:
            return ToolResult(success=False, error=str(e))

    async def get_store_metrics(
        self, store_id: str, period: str = "30d"
    ) -> ToolResult:
        """查询门店经营指标"""
        try:
            client = await self._get_client()
            response = await client.get(
                f"{self.base_url}/api/v1/health/store/{store_id}/metrics",
                params={"period": period},
            )
            response.raise_for_status()
            data = response.json()
            return ToolResult(success=True, data=data.get("data"))
        except Exception as e:
            return ToolResult(success=False, error=str(e))

    async def get_region_benchmarks(self, region_code: str) -> ToolResult:
        """查询行业基准"""
        try:
            client = await self._get_client()
            response = await client.get(
                f"{self.base_url}/api/v1/health/region/{region_code}/benchmarks",
            )
            response.raise_for_status()
            data = response.json()
            return ToolResult(success=True, data=data.get("data"))
        except Exception as e:
            return ToolResult(success=False, error=str(e))

    async def get_competitive_landscape(self, region: str) -> ToolResult:
        """查询竞争态势"""
        try:
            client = await self._get_client()
            response = await client.get(
                f"{self.base_url}/api/v1/competitor/landscape",
                params={"region": region},
            )
            response.raise_for_status()
            data = response.json()
            return ToolResult(success=True, data=data.get("data"))
        except Exception as e:
            return ToolResult(success=False, error=str(e))

    async def close(self):
        """关闭 HTTP 客户端"""
        if self._client:
            await self._client.aclose()
            self._client = None
