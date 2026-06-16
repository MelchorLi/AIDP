"""
知识图谱查询 API

提供:
  - 价格弹性查询
  - 相似案例查询
  - 竞品关系网络查询
  - 历史诊断查询
"""

from typing import Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from common.models import APIResponse
from common.logger import logger
from module_03_knowledge_graph.src.graph_db.query_executor import KGQueryExecutor

router = APIRouter()
_executor = KGQueryExecutor()


class PriceElasticityItem(BaseModel):
    """价格弹性记录"""
    record_id: str
    region: str
    product_category: str
    period_month: str
    elasticity_coefficient: float
    confidence_score: float


class DiagnosisCaseItem(BaseModel):
    """诊断案例"""
    case_id: str
    store_id: str
    health_score: float
    similarities: list[dict] = Field(default_factory=list)


class CompetitorNetworkItem(BaseModel):
    """竞品关系网络"""
    brand_name: str
    competitor_store: str
    distance_km: float
    our_store: str
    our_store_id: str


@router.get("/price-elasticity", response_model=APIResponse[list[PriceElasticityItem]])
async def get_price_elasticity(
    region: str = Query(..., description="区域编码"),
    product_category: str = Query(..., description="商品品类"),
    lookback_months: int = Query(default=12, ge=1, le=36, description="回溯月数"),
):
    """
    查询历史价格弹性数据

    用于场景1(竞品监控) 和场景3(采购推荐)。
    """
    logger.info(f"查询价格弹性: region={region}, category={product_category}")
    result = await _executor.query_price_elasticity(
        region, product_category, lookback_months
    )
    items = []
    for record in result.records:
        pe = record.get("pe", {})
        items.append(PriceElasticityItem(
            record_id=pe.get("record_id", ""),
            region=pe.get("region_code", ""),
            product_category=pe.get("product_category", ""),
            period_month=pe.get("period_month", ""),
            elasticity_coefficient=float(pe.get("elasticity_coefficient", 0)),
            confidence_score=float(pe.get("confidence_score", 0)),
        ))
    return APIResponse(success=True, data=items)


@router.get("/similar-cases", response_model=APIResponse[list[DiagnosisCaseItem]])
async def get_similar_cases(
    store_id: str = Query(..., description="门店ID"),
    top_k: int = Query(default=5, ge=1, le=10, description="返回案例数"),
):
    """
    查询相似历史诊断案例

    用于场景2(健康度诊断)，为 LLM 提供历史参考。
    """
    logger.info(f"查询相似案例: store_id={store_id}, top_k={top_k}")
    result = await _executor.query_similar_diagnosis_cases(store_id, top_k)
    items = []
    for record in result.records:
        other = record.get("other", {})
        items.append(DiagnosisCaseItem(
            case_id=other.get("case_id", ""),
            store_id=other.get("store_id", ""),
            health_score=float(other.get("health_score", 0)),
            similarities=[{
                "score": record.get("similarity_score", 0),
                "issues": record.get("issues", []),
                "suggestions": record.get("suggestions", []),
            }],
        ))
    return APIResponse(success=True, data=items)


@router.get("/competitor-network", response_model=APIResponse[list[CompetitorNetworkItem]])
async def get_competitor_network(
    brand: str = Query(..., description="竞品品牌名称"),
    region: str = Query(..., description="区域编码"),
):
    """
    查询竞品关系网络

    用于场景1(竞品监控)，了解竞品门店分布和竞争关系。
    """
    logger.info(f"查询竞品网络: brand={brand}, region={region}")
    result = await _executor.query_competitor_network(brand, region)
    items = []
    for record in result.records:
        items.append(CompetitorNetworkItem(
            brand_name=record.get("brand_name", brand),
            competitor_store=record.get("competitor_store", ""),
            distance_km=float(record.get("distance_km", 0)),
            our_store=record.get("our_store", ""),
            our_store_id=record.get("our_store_id", ""),
        ))
    return APIResponse(success=True, data=items)


@router.get("/history/{store_id}", response_model=APIResponse[list[DiagnosisCaseItem]])
async def get_store_diagnosis_history(
    store_id: str,
    limit: int = Query(default=10, ge=1, le=50),
):
    """
    查询门店历史诊断记录

    用于追踪门店健康度变化趋势。
    """
    result = await _executor.query_historical_diagnoses(store_id, limit)
    items = []
    for record in result.records:
        dc = record.get("dc", {})
        items.append(DiagnosisCaseItem(
            case_id=dc.get("case_id", ""),
            store_id=dc.get("store_id", ""),
            health_score=float(dc.get("health_score", 0)),
        ))
    return APIResponse(success=True, data=items)
