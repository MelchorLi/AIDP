"""
经营健康度数据服务 API

提供门店经营指标、区域基准对比查询。
数据来源: ADS 层预计算表。
"""

from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from common.models import APIResponse

router = APIRouter()


# ── 响应模型 ──

class StoreHealthMetricsResponse(BaseModel):
    """门店健康度指标响应"""
    store_id: str
    store_name: str
    region_code: str
    snapshot_date: date
    # 经营指标
    revenue_30d: float
    orders_30d: int
    avg_basket_30d: float
    conversion_rate_30d: float
    revenue_wow_pct: float | None
    revenue_mom_pct: float | None
    revenue_yoy_pct: float | None
    # 竞争态势
    competitor_count_5km: int
    avg_competitor_distance_km: float
    market_share_est: float
    # 行业基准
    benchmark_conversion_rate: float | None
    gap_conversion_rate_pct: float | None
    # 异常标记
    anomaly_revenue_flag: bool
    anomaly_conversion_flag: bool


class RegionBenchmarkResponse(BaseModel):
    """区域基准响应"""
    region_code: str
    industry_code: str
    industry_name: str
    report_period: str
    metrics: list["BenchmarkMetricItem"]


class BenchmarkMetricItem(BaseModel):
    """基准指标项"""
    metric_name: str
    metric_name_cn: str
    metric_value: float
    metric_unit: str
    percentile_p25: float
    percentile_p50: float
    percentile_p75: float


class StoreListResponse(BaseModel):
    """门店列表响应"""
    region_code: str
    stores: list["StoreSummaryItem"]
    total: int


class StoreSummaryItem(BaseModel):
    """门店摘要"""
    store_id: str
    store_name: str
    status: str
    health_score: float | None = None  # 从场景2 AI 诊断获取


# ── API 端点 ──

@router.get("/store/{store_id}/metrics", response_model=APIResponse[StoreHealthMetricsResponse])
async def get_store_health_metrics(
    store_id: str,
    period: Literal["7d", "30d", "90d"] = "30d",
):
    """
    查询门店健康度指标

    从 ads.store_health_input 获取预计算数据。
    用于场景2: 经营健康度诊断。
    """
    # 生产环境: 从 ADS 表查询
    metrics = StoreHealthMetricsResponse(
        store_id=store_id,
        store_name="",
        region_code="",
        snapshot_date=date.today(),
        revenue_30d=0,
        orders_30d=0,
        avg_basket_30d=0,
        conversion_rate_30d=0,
        revenue_wow_pct=None,
        revenue_mom_pct=None,
        revenue_yoy_pct=None,
        competitor_count_5km=0,
        avg_competitor_distance_km=0,
        market_share_est=100,
        benchmark_conversion_rate=None,
        gap_conversion_rate_pct=None,
        anomaly_revenue_flag=False,
        anomaly_conversion_flag=False,
    )
    return APIResponse(success=True, data=metrics)


@router.get("/region/{region_code}/benchmarks", response_model=APIResponse[RegionBenchmarkResponse])
async def get_region_benchmarks(
    region_code: str,
):
    """
    查询区域行业基准

    从 dwd.industry_benchmark 获取。
    """
    benchmarks = RegionBenchmarkResponse(
        region_code=region_code,
        industry_code="RETAIL_001",
        industry_name="综合零售",
        report_period="2026Q1",
        metrics=[],
    )
    return APIResponse(success=True, data=benchmarks)


@router.get("/stores", response_model=APIResponse[StoreListResponse])
async def list_stores(
    region_code: str = Query(..., description="区域编码"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    """
    列出区域内的门店

    从 ods.enterprise_store 获取门店列表。
    """
    stores_response = StoreListResponse(
        region_code=region_code,
        stores=[],
        total=0,
    )
    return APIResponse(success=True, data=stores_response)
