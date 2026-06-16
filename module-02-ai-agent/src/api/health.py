"""
经营健康度诊断 Agent API (场景2)

POST /api/v1/agent/health/diagnose
  - 融合企业/位置/域外数据 + KG 历史案例
  - LLM 五维度诊断评分
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from common.models import APIResponse, HealthDiagnosisResult, HealthDimensions, DiagnosisIssue
from common.logger import logger
from module_02_ai_agent.src.agent.orchestrator import AgentConfig, AgentOrchestrator

router = APIRouter()


class HealthDiagnosisRequest(BaseModel):
    """健康度诊断请求"""
    store_id: str = Field(description="门店ID")
    include_benchmarks: bool = Field(default=True, description="是否包含行业基准对比")


class HealthDiagnosisResponse(BaseModel):
    """健康度诊断响应 (与场景2伪代码输出一致)"""
    store_id: str
    health_score: float
    dimensions: dict  # 五维度评分
    issues: list[dict]
    suggestions: list[str]
    confidence: float = 0.0
    diagnosis_date: datetime = Field(default_factory=datetime.now)


@router.post("/diagnose", response_model=APIResponse[HealthDiagnosisResponse])
async def diagnose_health(request: HealthDiagnosisRequest):
    """
    场景2: 经营健康度诊断

    融合逻辑:
      1. 企业数据: 内部经营指标
      2. 位置数据: 周边环境/竞争距离
      3. 域外数据: 行业基准
      4. 知识图谱: 历史相似诊断案例
      5. LLM 融合诊断 → 五维度评分
    """
    logger.info(f"健康度诊断请求: store={request.store_id}")

    config = AgentConfig(
        scenario="health_diagnosis",
        enable_rag=True,
        enable_kg=True,
        enable_hitl=True,
        confidence_threshold=0.7,
    )

    orchestrator = AgentOrchestrator(config)
    result = await orchestrator.run({
        "store_id": request.store_id,
        "include_benchmarks": request.include_benchmarks,
    })

    return APIResponse(
        success=True,
        data=HealthDiagnosisResponse(**result),
    )
