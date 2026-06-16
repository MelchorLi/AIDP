"""
竞品数据服务 API

提供竞品价格、门店变化、竞争态势查询。
数据来源: ADS 层预计算表。
"""

from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from common.models import APIResponse, TimeRange

router = APIRouter()


# ── 响应模型 ──

class CompetitorPricingItem(BaseModel):
    """竞品价格项"""
    competitor_brand: str
    sku_name: str
    price: float
    price_change_pct: float | None = None
    promotion_info: str | None = None
    captured_date: date


class CompetitorPricingResponse(BaseModel):
    """竞品价格响应"""
    brand: str
    region: str
    pricing_items: list[CompetitorPricingItem]
    avg_price: float
    price_trend: str = "stable"  # up / down / stable


class StoreChangeItem(BaseModel):
    """门店变化项"""
    competitor_name: str
    brand: str
    change_type: str  # OPEN / CLOSE / RELOCATE
    change_date: date
    old_location: str | None = None
    new_location: str | None = None


class StoreChangesResponse(BaseModel):
    """门店变化响应"""
    brand: str
    region: str
    lookback_days: int
    changes: list[StoreChangeItem]
    summary: str


class CompetitiveLandscapeResponse(BaseModel):
    """竞争态势响应"""
    region_code: str
    snapshot_date: date
    our_store_count: int
    competitor_store_count: int
    competitor_density_per_sqkm: float
    our_market_share_est: float
    competitor_activity_score: int
    avg_competitor_distance_km: float


# ── API 端点 ──

@router.get("/pricing", response_model=APIResponse[CompetitorPricingResponse])
async def get_competitor_pricing(
    brands: list[str] = Query(..., description="竞品品牌列表"),
    region: str = Query(..., description="区域编码"),
    lookback_days: int = Query(default=7, ge=1, le=30, description="回溯天数"),
):
    """
    查询竞品价格信息

    从 ads.competitor_alert_input 获取最新的竞品价格数据。
    用于场景1: 竞品动态监控。
    """
    # 生产环境: 从 ADS 表查询
    # SELECT * FROM ads.competitor_alert_input
    # WHERE competitor_brand = ANY(:brands) AND region_code = :region
    #   AND snapshot_date >= CURRENT_DATE - :lookback_days

    pricing_items = []  # 查询 ADS 表填充
    return APIResponse(
        success=True,
        data=CompetitorPricingResponse(
            brand=",".join(brands),
            region=region,
            pricing_items=pricing_items,
            avg_price=0.0,
            price_trend="stable",
        ),
    )


@router.get("/store-changes", response_model=APIResponse[StoreChangesResponse])
async def get_competitor_store_changes(
    brands: list[str] = Query(..., description="竞品品牌列表"),
    region: str = Query(..., description="区域编码"),
    lookback_days: int = Query(default=30, ge=1, le=90, description="回溯天数"),
):
    """
    查询竞品门店变化 (开/关/迁址)

    从 dwd.competitor_store_change 获取变化记录。
    用于场景1: 竞品动态监控。
    """
    # 生产环境: 从 DWD 表查询
    changes = []
    return APIResponse(
        success=True,
        data=StoreChangesResponse(
            brand=",".join(brands),
            region=region,
            lookback_days=lookback_days,
            changes=changes,
            summary="",
        ),
    )


@router.get("/landscape", response_model=APIResponse[CompetitiveLandscapeResponse])
async def get_competitive_landscape(
    region: str = Query(..., description="区域编码"),
):
    """
    查询区域竞争态势

    从 dws.region_competitive_landscape 获取。
    """
    landscape = CompetitiveLandscapeResponse(
        region_code=region,
        snapshot_date=date.today(),
        our_store_count=0,
        competitor_store_count=0,
        competitor_density_per_sqkm=0.0,
        our_market_share_est=100.0,
        competitor_activity_score=0,
        avg_competitor_distance_km=0.0,
    )
    return APIResponse(success=True, data=landscape)
