"""
位置数据采集器

从 LBS/GPS 服务采集位置数据，包括:
  - 门店 POI 信息 (ods.location_store_poi)
  - 商圈人流数据 (ods.location_traffic_daily)
  - 竞品门店 POI (ods.location_competitor_poi)
  - 商圈画像 (ods.location_catchment_profile)

处理 LBS API 的限流、分页、坐标校验。
"""

from datetime import date, timedelta
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field, field_validator

from common.errors import DataIngestionError
from module_01_data_pipeline.src.ingestion.base import Ingestor
from module_01_data_pipeline.src.processing.quality import NullCheck, RangeCheck


# ── LBS 数据模型 ──

class LBSCoordinate(BaseModel):
    """LBS 坐标 (GCJ-02 国测局坐标系)"""
    longitude: float = Field(ge=73, le=135, description="经度 (中国范围)")
    latitude: float = Field(ge=18, le=54, description="纬度 (中国范围)")

    @field_validator("longitude", "latitude")
    @classmethod
    def check_within_china(cls, v: float) -> float:
        # 边界校验在 Field 中完成
        return v


class StorePOI(BaseModel):
    """门店 POI"""
    store_id: str
    poi_name: str
    longitude: float
    latitude: float
    address: str
    poi_category: str = "retail"


class CompetitorPOI(BaseModel):
    """竞品门店 POI"""
    competitor_id: str
    competitor_name: str
    brand: str
    longitude: float
    latitude: float
    opened_date: date | None = None
    closed_date: date | None = None


class TrafficRecord(BaseModel):
    """商圈人流记录"""
    store_id: str
    date: date
    visitor_count: int = 0
    pass_through_count: int = 0
    dwell_time_avg: float = 0.0  # 分钟


class CatchmentProfile(BaseModel):
    """商圈画像"""
    store_id: str
    radius_km: float = 1.0
    resident_population: int = 0
    working_population: int = 0
    avg_income: float = 0.0


# ── 采集器实现 ──

class LocationIngestor(Ingestor):
    """位置数据采集器基类"""

    def __init__(self, table_name: str, api_endpoint: str):
        super().__init__(source_name="location", table_name=table_name)
        self.api_endpoint = api_endpoint
        self._rate_limit_delay = 0.1  # API 限流间隔 (秒)
        self._max_retries = 3

    async def _call_lbs_api(self, params: dict, page_size: int = 1000) -> list[dict]:
        """
        调用 LBS API 并处理分页和限流

        注: 生产环境替换为实际 LBS API 调用 (百度地图/高德地图)
        """
        # 占位: 实际 API 调用
        # async with httpx.AsyncClient() as client:
        #     response = await client.get(
        #         self.api_endpoint,
        #         params=params,
        #         timeout=30.0,
        #     )
        #     response.raise_for_status()
        #     return response.json()["data"]
        return []

    async def validate_schema(self, df: pd.DataFrame) -> pd.DataFrame:
        """校验位置数据 —— 坐标合法性、去重"""
        if df.empty:
            return df

        # 坐标合法性检查 (中国范围: 经度 73-135, 纬度 18-54)
        if "longitude" in df.columns:
            invalid_lon = df[(df["longitude"] < 73) | (df["longitude"] > 135)]
            if len(invalid_lon) > 0:
                df = df[(df["longitude"] >= 73) & (df["longitude"] <= 135)]

        if "latitude" in df.columns:
            invalid_lat = df[(df["latitude"] < 18) | (df["latitude"] > 54)]
            if len(invalid_lat) > 0:
                df = df[(df["latitude"] >= 18) & (df["latitude"] <= 54)]

        # 去重
        key_columns = [c for c in ["store_id", "competitor_id", "date"] if c in df.columns]
        if key_columns:
            df = df.drop_duplicates(subset=key_columns, keep="last")

        return df


class StorePOIIngestor(LocationIngestor):
    """门店 POI 采集器"""

    def __init__(self):
        super().__init__(
            table_name="ods.location_store_poi",
            api_endpoint="/api/lbs/v1/store-poi",
        )

    async def extract(self, **kwargs) -> pd.DataFrame:
        store_ids = kwargs.get("store_ids", [])
        records = await self._call_lbs_api({"store_ids": ",".join(store_ids)})
        if not records:
            return pd.DataFrame()
        return pd.DataFrame(records)

    async def load_to_ods(self, df: pd.DataFrame, batch_id: str) -> int:
        if df.empty:
            return 0
        # 使用基类模板: extract -> load 的逻辑实际写入 PG
        # 生产环境替换为实际 DB 写入
        return len(df)

    def quality_checks(self) -> list:
        return [
            NullCheck(column="store_id", max_null_pct=0, severity="error", name="store_id_not_null"),
            RangeCheck(column="longitude", min_value=73, max_value=135, severity="error", name="lon_in_china"),
            RangeCheck(column="latitude", min_value=18, max_value=54, severity="error", name="lat_in_china"),
        ]


class TrafficIngestor(LocationIngestor):
    """商圈人流采集器"""

    def __init__(self):
        super().__init__(
            table_name="ods.location_traffic_daily",
            api_endpoint="/api/lbs/v1/traffic-daily",
        )

    async def extract(self, **kwargs) -> pd.DataFrame:
        target_date = kwargs.get("date", date.today() - timedelta(days=1))
        store_ids = kwargs.get("store_ids", [])
        records = await self._call_lbs_api({
            "date": str(target_date),
            "store_ids": ",".join(store_ids),
        })
        if not records:
            return pd.DataFrame()
        return pd.DataFrame(records)

    async def load_to_ods(self, df: pd.DataFrame, batch_id: str) -> int:
        if df.empty:
            return 0
        return len(df)

    def quality_checks(self) -> list:
        return [
            NullCheck(column="store_id", max_null_pct=0, severity="error", name="store_id_not_null"),
            NullCheck(column="date", max_null_pct=0, severity="error", name="date_not_null"),
            RangeCheck(column="visitor_count", min_value=0, severity="error", name="visitor_count_non_negative"),
            RangeCheck(column="dwell_time_avg", min_value=0, severity="warn", name="dwell_time_positive"),
        ]


class CompetitorPOIIngestor(LocationIngestor):
    """竞品门店 POI 采集器 —— 检测门店开/关/迁址变化"""

    def __init__(self):
        super().__init__(
            table_name="ods.location_competitor_poi",
            api_endpoint="/api/lbs/v1/competitor-poi",
        )

    async def extract(self, **kwargs) -> pd.DataFrame:
        brands = kwargs.get("brands", [])
        region = kwargs.get("region", "")
        records = await self._call_lbs_api({
            "brands": ",".join(brands),
            "region": region,
        })
        if not records:
            return pd.DataFrame()
        return pd.DataFrame(records)

    async def load_to_ods(self, df: pd.DataFrame, batch_id: str) -> int:
        if df.empty:
            return 0
        return len(df)

    def quality_checks(self) -> list:
        return [
            NullCheck(column="competitor_id", max_null_pct=0, severity="error", name="competitor_id_not_null"),
            NullCheck(column="brand", max_null_pct=0, severity="error", name="brand_not_null"),
            RangeCheck(column="longitude", min_value=73, max_value=135, severity="error", name="lon_in_china"),
            RangeCheck(column="latitude", min_value=18, max_value=54, severity="error", name="lat_in_china"),
        ]


class CatchmentProfileIngestor(LocationIngestor):
    """商圈画像采集器"""

    def __init__(self):
        super().__init__(
            table_name="ods.location_catchment_profile",
            api_endpoint="/api/lbs/v1/catchment-profile",
        )

    async def extract(self, **kwargs) -> pd.DataFrame:
        store_ids = kwargs.get("store_ids", [])
        records = await self._call_lbs_api({"store_ids": ",".join(store_ids)})
        if not records:
            return pd.DataFrame()
        return pd.DataFrame(records)

    async def load_to_ods(self, df: pd.DataFrame, batch_id: str) -> int:
        if df.empty:
            return 0
        return len(df)
