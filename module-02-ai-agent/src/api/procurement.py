"""
智能采购推荐 Agent API (场景3)

POST /api/v1/agent/procurement/recommend
  - 融合库存 + 销售速度 + 竞品价格 + 价格弹性
  - LLM 推荐采购方案
"""

from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from common.models import APIResponse
from common.logger import logger
from module_02_ai_agent.src.agent.orchestrator import AgentConfig, AgentOrchestrator

router = APIRouter()


class ProcurementRecommendRequest(BaseModel):
    """采购推荐请求"""
    region: str = Field(description="区域编码")
    store_ids: Optional[list[str]] = Field(default=None, description="指定门店 (为空则全区域)")
    min_urgency_score: float = Field(default=30.0, description="最低紧急度分数阈值")


class ProcurementItem(BaseModel):
    """采购推荐项"""
    store_id: str
    sku_id: str
    sku_name: str
    recommended_order_qty: int
    urgency: str  # critical / high / medium / low
    reasoning: str
    expected_margin_impact: float


class ProcurementSummary(BaseModel):
    """采购摘要"""
    total_recommendations: int
    total_estimated_cost: float
    critical_items: int
    margin_opportunity: float


class ProcurementRecommendResponse(BaseModel):
    """采购推荐响应"""
    recommendations: list[ProcurementItem]
    summary: ProcurementSummary
    confidence: float = 0.0
    generated_at: datetime = Field(default_factory=datetime.now)


@router.post("/recommend", response_model=APIResponse[ProcurementRecommendResponse])
async def recommend_procurement(request: ProcurementRecommendRequest):
    """
    场景3: 智能采购推荐

    推荐逻辑:
      1. 库存紧张度 (stock_days vs safety_stock)
      2. 销售速度 (top 25% 优先)
      3. 竞品价格差距 (有利可提价)
      4. 价格弹性参考
      5. 季节性因子
    """
    logger.info(f"采购推荐请求: region={request.region}")

    config = AgentConfig(
        scenario="procurement_recommend",
        enable_rag=True,
        enable_kg=True,
        enable_hitl=True,
        confidence_threshold=0.7,
    )

    orchestrator = AgentOrchestrator(config)
    result = await orchestrator.run({
        "region": request.region,
        "store_ids": request.store_ids,
        "min_urgency_score": request.min_urgency_score,
        "analysis_date": str(date.today()),
    })

    return APIResponse(
        success=True,
        data=ProcurementRecommendResponse(**result),
    )
