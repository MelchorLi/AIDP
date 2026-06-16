"""
端到端场景编排 API

组合调用模块1(数据) + 模块2(AI) + 模块3(KG)，
提供面向业务端的统一推理接口。
"""

from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel, Field

from common.models import APIResponse
from common.logger import get_trace_id, logger

router = APIRouter()


class ScenarioRequest(BaseModel):
    """场景请求基类"""
    trace_id: str = Field(default="", description="链路追踪ID")


class CompetitorMonitorScenarioRequest(ScenarioRequest):
    """场景1: 竞品监控"""
    brands: list[str] = Field(description="竞品品牌列表")
    region: str = Field(description="区域编码")
    lookback_days: int = Field(default=7, ge=1, le=30)


class HealthDiagnosisScenarioRequest(ScenarioRequest):
    """场景2: 健康度诊断"""
    store_id: str = Field(description="门店ID")


class ProcurementScenarioRequest(ScenarioRequest):
    """场景3: 采购推荐"""
    region: str = Field(description="区域编码")
    store_ids: list[str] | None = Field(default=None, description="指定门店")


@router.post("/scenarios/competitor-monitor")
async def scenario_competitor_monitor(
    request: CompetitorMonitorScenarioRequest,
):
    """
    端到端场景1: 竞品监控

    调用链:
      1. 模块1: 查询 ADS 竞品预计算数据
      2. 模块3: 查询 KG 价格弹性
      3. 模块2: LLM 融合分析
      4. 输出: alert_level + 影响评估 + 应对建议
    """
    logger.info(
        f"端到端-场景1: brands={request.brands}, region={request.region}"
    )

    # 实际调用 Agent Orchestrator
    from module_02_ai_agent.src.agent.orchestrator import AgentConfig, AgentOrchestrator

    config = AgentConfig(scenario="competitor_monitor")
    orchestrator = AgentOrchestrator(config)
    result = await orchestrator.run({
        "brands": request.brands,
        "region": request.region,
        "lookback_days": request.lookback_days,
    })

    return APIResponse(success=True, data=result)


@router.post("/scenarios/health-diagnosis")
async def scenario_health_diagnosis(
    request: HealthDiagnosisScenarioRequest,
):
    """
    端到端场景2: 健康度诊断

    调用链:
      1. 模块1: 查询 ADS 健康度预计算数据
      2. 模块3: 查询 KG 相似案例
      3. 模块2: LLM 五维度诊断
      4. 输出: health_score + 问题诊断 + 改进建议
    """
    logger.info(f"端到端-场景2: store_id={request.store_id}")

    from module_02_ai_agent.src.agent.orchestrator import AgentConfig, AgentOrchestrator

    config = AgentConfig(scenario="health_diagnosis")
    orchestrator = AgentOrchestrator(config)
    result = await orchestrator.run({
        "store_id": request.store_id,
        "include_benchmarks": True,
    })

    return APIResponse(success=True, data=result)


@router.post("/scenarios/procurement-recommend")
async def scenario_procurement_recommend(
    request: ProcurementScenarioRequest,
):
    """
    端到端场景3: 采购推荐

    调用链:
      1. 模块1: 查询 ADS 采购预计算数据
      2. 模块3: 查询 KG 价格弹性
      3. 模块2: LLM 推荐采购方案
      4. 输出: 采购建议 + 紧急度 + 毛利预估
    """
    logger.info(f"端到端-场景3: region={request.region}")

    from module_02_ai_agent.src.agent.orchestrator import AgentConfig, AgentOrchestrator

    config = AgentConfig(scenario="procurement_recommend")
    orchestrator = AgentOrchestrator(config)
    result = await orchestrator.run({
        "region": request.region,
        "store_ids": request.store_ids,
        "analysis_date": str(datetime.now().date()),
    })

    return APIResponse(success=True, data=result)
