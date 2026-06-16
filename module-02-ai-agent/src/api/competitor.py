"""
竞品监控 Agent API (场景1)

POST /api/v1/agent/competitor/monitor
  - 融合企业/位置/域外数据 + KG 查询
  - LLM 分析竞品动作，生成影响评估
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from common.models import APIResponse, CompetitorAlertResult
from common.logger import logger, get_trace_id
from module_02_ai_agent.src.agent.orchestrator import AgentConfig, AgentOrchestrator

router = APIRouter()


class CompetitorMonitorRequest(BaseModel):
    """竞品监控请求"""
    brands: list[str] = Field(description="关注的竞品品牌列表")
    region: str = Field(description="区域编码")
    lookback_days: int = Field(default=7, ge=1, le=30, description="回溯天数")


class CompetitorMonitorResponse(BaseModel):
    """竞品监控响应 (与场景1伪代码输出一致)"""
    alert_level: str  # 高/中/低
    impact_reason: str
    suggested_action: str
    affected_stores: list[str]
    confidence: float = 0.0
    evidence: list[dict] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=datetime.now)


@router.post("/monitor", response_model=APIResponse[CompetitorMonitorResponse])
async def monitor_competitors(
    request: CompetitorMonitorRequest,
):
    """
    场景1: 竞品动态监控与预警

    融合逻辑:
      1. 域外数据: 竞品价格/促销
      2. 位置数据: 竞品门店变化
      3. 企业数据: 自身受影响情况
      4. 知识图谱: 历史价格弹性
      5. LLM 融合分析
    """
    logger.info(
        f"竞品监控请求: brands={request.brands}, region={request.region}"
    )

    # 构建 Agent 配置
    config = AgentConfig(
        scenario="competitor_monitor",
        enable_rag=True,
        enable_kg=True,
        enable_hitl=True,
        confidence_threshold=0.7,
    )

    # 执行 Agent
    orchestrator = AgentOrchestrator(config)
    result = await orchestrator.run({
        "brands": request.brands,
        "region": request.region,
        "lookback_days": request.lookback_days,
    })

    return APIResponse(
        success=True,
        data=CompetitorMonitorResponse(**result),
    )
