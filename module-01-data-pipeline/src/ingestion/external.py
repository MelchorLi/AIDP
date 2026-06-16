"""
域外数据采集器

从外部数据源采集数据，包括:
  - 竞品价格/促销 (ods.external_competitor_pricing)  —— 爬虫/采购
  - 行业基准数据 (ods.external_industry_benchmark)    —— 行业报告
  - 社交媒体舆情 (ods.external_social_sentiment)      —— 社交 API

外部数据源异构性强，每个采集器独立处理。
"""

from datetime import date, datetime
from typing import Any

import pandas as pd

from common.config import get_settings
from module_01_data_pipeline.src.ingestion.base import Ingestor
from module_01_data_pipeline.src.processing.quality import NullCheck, RangeCheck


class ExternalIngestor(Ingestor):
    """域外数据采集器基类"""

    def __init__(self, table_name: str, source_type: str):
        super().__init__(source_name="external", table_name=table_name)
        self.source_type = source_type  # crawler / procurement / industry_report / social_media

    async def validate_schema(self, df: pd.DataFrame) -> pd.DataFrame:
        """统一校验 —— 域外数据质量参差不齐，需严格清洗"""
        if df.empty:
            return df

        # 添加来源标记
        df["source_type"] = self.source_type
        df["captured_date"] = df.get("captured_date", datetime.now().date())

        # 去除全空行
        df = df.dropna(how="all")

        # 文本字段去首尾空格
        str_cols = df.select_dtypes(include=["object"]).columns
        for col in str_cols:
            df[col] = df[col].str.strip()

        return df


class CompetitorPricingIngestor(ExternalIngestor):
    """竞品价格采集器 —— 从爬虫/采购系统获取竞品 SKU 价格"""

    def __init__(self):
        super().__init__(
            table_name="ods.external_competitor_pricing",
            source_type="crawler",
        )

    async def extract(self, **kwargs) -> pd.DataFrame:
        """
        获取竞品价格数据

        数据来源:
          - 爬虫系统: 定期抓取竞品电商页面
          - 数据采购: 从第三方数据供应商获取
        """
        brands = kwargs.get("brands", [])
        # 生产环境: 从爬虫结果表或数据供应商 API 获取
        # 此处模拟返回结构
        return pd.DataFrame(columns=[
            "competitor_brand", "sku_name", "price", "promotion_info",
            "source_url", "captured_date",
        ])

    async def load_to_ods(self, df: pd.DataFrame, batch_id: str) -> int:
        if df.empty:
            return 0
        return len(df)

    def quality_checks(self) -> list:
        return [
            NullCheck(column="competitor_brand", max_null_pct=0, severity="error", name="brand_not_null"),
            NullCheck(column="sku_name", max_null_pct=0.05, severity="warn", name="sku_name_mostly_present"),
            NullCheck(column="price", max_null_pct=0.05, severity="error", name="price_mostly_present"),
            RangeCheck(column="price", min_value=0.01, severity="error", name="price_positive"),
        ]


class IndustryBenchmarkIngestor(ExternalIngestor):
    """行业基准数据采集器"""

    def __init__(self):
        super().__init__(
            table_name="ods.external_industry_benchmark",
            source_type="industry_report",
        )

    async def extract(self, **kwargs) -> pd.DataFrame:
        """获取行业基准数据 —— 来自行业报告、数据采购"""
        industry_codes = kwargs.get("industry_codes", [])
        return pd.DataFrame(columns=[
            "industry_code", "metric_name", "metric_value",
            "percentile_p25", "percentile_p50", "percentile_p75",
            "report_period", "data_source",
        ])

    async def load_to_ods(self, df: pd.DataFrame, batch_id: str) -> int:
        if df.empty:
            return 0
        return len(df)

    def quality_checks(self) -> list:
        return [
            NullCheck(column="industry_code", max_null_pct=0, severity="error", name="industry_code_not_null"),
            NullCheck(column="metric_name", max_null_pct=0, severity="error", name="metric_name_not_null"),
            NullCheck(column="metric_value", max_null_pct=0, severity="error", name="metric_value_not_null"),
            RangeCheck(column="percentile_p50", min_value=0, severity="warn", name="p50_positive"),
        ]


class SocialSentimentIngestor(ExternalIngestor):
    """社交媒体舆情采集器"""

    def __init__(self):
        super().__init__(
            table_name="ods.external_social_sentiment",
            source_type="social_media",
        )

    async def extract(self, **kwargs) -> pd.DataFrame:
        """获取社交媒体舆情 —— 来自微博/抖音/小红书等平台的舆情 API"""
        brands = kwargs.get("brands", [])
        date_range = kwargs.get("date_range", 7)
        return pd.DataFrame(columns=[
            "brand_name", "platform", "sentiment_score",
            "mention_count", "trend_direction", "captured_date",
        ])

    async def load_to_ods(self, df: pd.DataFrame, batch_id: str) -> int:
        if df.empty:
            return 0
        return len(df)

    def quality_checks(self) -> list:
        return [
            NullCheck(column="brand_name", max_null_pct=0, severity="error", name="brand_not_null"),
            NullCheck(column="platform", max_null_pct=0, severity="error", name="platform_not_null"),
            RangeCheck(column="sentiment_score", min_value=-1, max_value=1, severity="warn", name="sentiment_in_range"),
        ]
