"""
模块1: 数据采集单元测试
"""

import pandas as pd
import pytest

from module_01_data_pipeline.src.ingestion.base import Ingestor, IngestionMetrics
from module_01_data_pipeline.src.ingestion.enterprise import (
    EnterpriseIngestor,
    SalesDailyIngestor,
    StoreIngestor,
)
from module_01_data_pipeline.src.processing.quality import (
    NullCheck,
    RangeCheck,
    UniquenessCheck,
    DistributionCheck,
    RegexCheck,
    ReferentialCheck,
    QualityCheck,
)


# ═══════════════════════════════════════════
# 数据质量检查单元测试
# ═══════════════════════════════════════════

class TestNullCheck:
    """空值率检查"""

    def test_pass_when_under_threshold(self):
        df = pd.DataFrame({"col_a": ["a", "b", "c", "d", "e"]})
        check = NullCheck(column="col_a", max_null_pct=0.2, name="test")
        result = check.execute(df)
        assert result.passed is True

    def test_fail_when_over_threshold(self):
        df = pd.DataFrame({"col_a": ["a", None, None, "d", None]})
        check = NullCheck(column="col_a", max_null_pct=0.2, name="test")
        result = check.execute(df)
        assert result.passed is False
        assert result.failed_count == 3

    def test_column_not_exists(self):
        df = pd.DataFrame({"col_a": [1, 2, 3]})
        check = NullCheck(column="col_b", max_null_pct=0.1, name="test")
        result = check.execute(df)
        assert result.passed is False
        assert "不存在" in result.detail

    def test_empty_dataframe(self):
        df = pd.DataFrame()
        check = NullCheck(column="col_a", max_null_pct=0.1, name="test")
        result = check.execute(df)
        assert result.passed is True  # 空 DF 空值率为 0


class TestRangeCheck:
    """数值范围检查"""

    def test_all_in_range(self):
        df = pd.DataFrame({"price": [10, 20, 30]})
        check = RangeCheck(column="price", min_value=0, max_value=100, name="test")
        result = check.execute(df)
        assert result.passed is True

    def test_out_of_range(self):
        df = pd.DataFrame({"price": [-5, 20, 150]})
        check = RangeCheck(column="price", min_value=0, max_value=100, name="test")
        result = check.execute(df)
        assert result.passed is False
        assert result.failed_count == 2

    def test_min_only(self):
        df = pd.DataFrame({"qty": [0, 5, 10]})
        check = RangeCheck(column="qty", min_value=0, name="test")
        result = check.execute(df)
        assert result.passed is True

    def test_max_only(self):
        df = pd.DataFrame({"qty": [10, 20, 35]})
        check = RangeCheck(column="qty", max_value=30, name="test")
        result = check.execute(df)
        assert result.passed is False


class TestUniquenessCheck:
    """唯一性检查"""

    def test_all_unique(self):
        df = pd.DataFrame({"id": ["a", "b", "c"], "name": ["x", "y", "z"]})
        check = UniquenessCheck(columns=["id"], name="test")
        result = check.execute(df)
        assert result.passed is True

    def test_has_duplicates(self):
        df = pd.DataFrame({"id": ["a", "b", "a"], "name": ["x", "y", "z"]})
        check = UniquenessCheck(columns=["id"], name="test")
        result = check.execute(df)
        assert result.passed is False

    def test_composite_unique(self):
        df = pd.DataFrame({"store": ["s1", "s1", "s2"], "date": ["d1", "d2", "d1"]})
        check = UniquenessCheck(columns=["store", "date"], name="test")
        result = check.execute(df)
        assert result.passed is True


class TestReferentialCheck:
    """引用完整性检查"""

    def test_basic_structure(self):
        df = pd.DataFrame({"store_id": ["s1", "s2", "s3"]})
        check = ReferentialCheck(
            column="store_id",
            foreign_table="ods.enterprise_store",
            foreign_column="store_id",
            name="test",
        )
        result = check.execute(df)
        # 不实际连接 DB，验证结构完整性
        assert result.total_count == 3


class TestRegexCheck:
    """正则格式检查"""

    def test_phone_pattern(self):
        df = pd.DataFrame({"phone": ["13800138000", "13900139000"]})
        check = RegexCheck(column="phone", pattern=r"^1[3-9]\d{9}$", pattern_name="手机号", name="test")
        result = check.execute(df)
        assert result.passed is True

    def test_invalid_phone(self):
        df = pd.DataFrame({"phone": ["12345", "13800138000"]})
        check = RegexCheck(column="phone", pattern=r"^1[3-9]\d{9}$", pattern_name="手机号", name="test")
        result = check.execute(df)
        assert result.passed is False


class TestDistributionCheck:
    """分布偏移检查"""

    def test_within_tolerance(self):
        df = pd.DataFrame({"value": [10, 11, 9, 10, 11]})
        check = DistributionCheck(
            column="value",
            reference_mean=10.0,
            reference_std=2.0,
            max_zscore=3.0,
            name="test",
        )
        result = check.execute(df)
        assert result.passed is True

    def test_drift_detected(self):
        df = pd.DataFrame({"value": [50, 51, 49, 50, 51]})
        check = DistributionCheck(
            column="value",
            reference_mean=10.0,
            reference_std=2.0,
            max_zscore=3.0,
            name="test",
        )
        result = check.execute(df)
        assert result.passed is False  # Z-score ≈ 40/2 = 20 > 3


# ═══════════════════════════════════════════
# Ingestor 单元测试
# ═══════════════════════════════════════════

class TestIngestionMetrics:
    """采集指标模型"""

    def test_default_values(self):
        metrics = IngestionMetrics(source="enterprise")
        assert metrics.source == "enterprise"
        assert metrics.records_extracted == 0
        assert metrics.records_loaded == 0
        assert metrics.started_at is not None


class TestEnterpriseIngestor:
    """企业数据采集器"""

    def test_quality_checks_for_sales_table(self):
        ingestor = SalesDailyIngestor()
        checks = ingestor.quality_checks()
        assert len(checks) >= 3  # 至少有 store_id, sales_amount, sales_qty 检查

    def test_quality_checks_for_store_table(self):
        ingestor = StoreIngestor()
        checks = ingestor.quality_checks()
        check_names = [c.name for c in checks]
        assert "store_id_not_null" in check_names
        assert "store_id_unique" in check_names

    def test_is_large_table(self):
        sales = SalesDailyIngestor()
        assert sales._is_large_table() is True

        store = StoreIngestor()
        assert store._is_large_table() is False
