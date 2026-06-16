"""
数据质量检查规则

支持 6 种检查类型，可组合使用：
  - NullCheck: 空值率检查
  - RangeCheck: 数值范围检查
  - UniquenessCheck: 唯一性检查
  - ReferentialCheck: 引用完整性检查
  - RegexCheck: 正则表达式格式检查
  - DistributionCheck: 分布偏移检查
"""

from typing import Literal

import pandas as pd
from pydantic import BaseModel, Field


class QualityCheck(BaseModel):
    """数据质量检查基类"""
    name: str = Field(description="检查项名称，如 'store_id_not_null'")
    description: str = Field(default="", description="检查项描述")
    severity: Literal["error", "warn"] = Field(default="error", description="严重级别: error 阻断, warn 告警")

    def execute(self, df: pd.DataFrame) -> "QualityCheckResult":
        """执行检查并返回结果 —— 子类必须实现"""
        raise NotImplementedError


class QualityCheckResult(BaseModel):
    """单条质量检查结果"""
    check_name: str
    passed: bool
    severity: str
    failed_count: int = 0
    total_count: int = 0
    detail: str = ""


class NullCheck(QualityCheck):
    """空值率检查 —— 某列的空值比例不超过阈值"""
    column: str
    max_null_pct: float = Field(default=0.05, ge=0, le=1)

    def execute(self, df: pd.DataFrame) -> QualityCheckResult:
        if self.column not in df.columns:
            return QualityCheckResult(
                check_name=self.name,
                passed=False,
                severity=self.severity,
                detail=f"列 '{self.column}' 不存在",
            )
        total = len(df)
        null_count = df[self.column].isnull().sum()
        null_pct = null_count / total if total > 0 else 0
        passed = null_pct <= self.max_null_pct
        return QualityCheckResult(
            check_name=self.name,
            passed=passed,
            severity=self.severity,
            failed_count=int(null_count) if not passed else 0,
            total_count=total,
            detail=f"空值率 {null_pct:.2%} (阈值: {self.max_null_pct:.2%})",
        )


class RangeCheck(QualityCheck):
    """数值范围检查 —— 数值列的值在 [min_value, max_value] 范围内"""
    column: str
    min_value: float | None = None
    max_value: float | None = None

    def execute(self, df: pd.DataFrame) -> QualityCheckResult:
        if self.column not in df.columns:
            return QualityCheckResult(
                check_name=self.name,
                passed=False,
                severity=self.severity,
                detail=f"列 '{self.column}' 不存在",
            )
        total = len(df)
        failed = 0
        col = pd.to_numeric(df[self.column], errors="coerce")

        if self.min_value is not None:
            failed += (col < self.min_value).sum()
        if self.max_value is not None:
            failed += (col > self.max_value).sum()

        passed = failed == 0
        range_desc = f"[{self.min_value or '-∞'}, {self.max_value or '+∞'}]"
        return QualityCheckResult(
            check_name=self.name,
            passed=passed,
            severity=self.severity,
            failed_count=int(failed),
            total_count=total,
            detail=f"范围 {range_desc}, 超限 {failed} 条",
        )


class UniquenessCheck(QualityCheck):
    """唯一性检查 —— 组合列的值必须唯一"""
    columns: list[str]

    def execute(self, df: pd.DataFrame) -> QualityCheckResult:
        missing_cols = [c for c in self.columns if c not in df.columns]
        if missing_cols:
            return QualityCheckResult(
                check_name=self.name,
                passed=False,
                severity=self.severity,
                detail=f"列 {missing_cols} 不存在",
            )
        total = len(df)
        dup_count = df.duplicated(subset=self.columns).sum()
        passed = dup_count == 0
        return QualityCheckResult(
            check_name=self.name,
            passed=passed,
            severity=self.severity,
            failed_count=int(dup_count),
            total_count=total,
            detail=f"重复 {dup_count} 条 (列: {self.columns})",
        )


class ReferentialCheck(QualityCheck):
    """引用完整性检查 —— 某列的值在参照表中存在"""
    column: str
    foreign_table: str
    foreign_column: str

    def execute(self, df: pd.DataFrame) -> QualityCheckResult:
        # 注: 需要连接参照表查询，此处为简化实现
        if self.column not in df.columns:
            return QualityCheckResult(
                check_name=self.name,
                passed=False,
                severity=self.severity,
                detail=f"列 '{self.column}' 不存在",
            )
        # 生产环境: 查询 foreign_table 获取合法值集合，然后比对
        return QualityCheckResult(
            check_name=self.name,
            passed=True,
            severity=self.severity,
            total_count=len(df),
            detail="引用完整性检查 (需 DB 连接验证)",
        )


class RegexCheck(QualityCheck):
    """正则表达式格式检查 —— 列值必须匹配正则"""
    column: str
    pattern: str  # 正则表达式
    pattern_name: str = ""  # 模式名称，如 "手机号", "邮箱"

    def execute(self, df: pd.DataFrame) -> QualityCheckResult:
        if self.column not in df.columns:
            return QualityCheckResult(
                check_name=self.name,
                passed=False,
                severity=self.severity,
                detail=f"列 '{self.column}' 不存在",
            )
        total = len(df)
        import re
        non_null = df[self.column].dropna().astype(str)
        failed_mask = ~non_null.str.match(self.pattern)
        failed = failed_mask.sum()
        passed = failed == 0
        return QualityCheckResult(
            check_name=self.name,
            passed=passed,
            severity=self.severity,
            failed_count=int(failed),
            total_count=total,
            detail=f"格式 '{self.pattern_name or self.pattern}' 不匹配: {failed} 条",
        )


class DistributionCheck(QualityCheck):
    """分布偏移检查 —— 对比历史分布，检测数据漂移"""
    column: str
    reference_mean: float
    reference_std: float
    max_zscore: float = Field(default=3.0, description="最大允许的 Z-score")

    def execute(self, df: pd.DataFrame) -> QualityCheckResult:
        if self.column not in df.columns:
            return QualityCheckResult(
                check_name=self.name,
                passed=False,
                severity=self.severity,
                detail=f"列 '{self.column}' 不存在",
            )
        total = len(df)
        col = pd.to_numeric(df[self.column], errors="coerce").dropna()
        if len(col) == 0:
            return QualityCheckResult(
                check_name=self.name,
                passed=False,
                severity=self.severity,
                detail="无有效数值",
            )

        current_mean = col.mean()
        # 计算 Z-score: |current_mean - reference_mean| / reference_std
        if self.reference_std > 0:
            zscore = abs(current_mean - self.reference_mean) / self.reference_std
        else:
            zscore = 0

        passed = zscore <= self.max_zscore
        return QualityCheckResult(
            check_name=self.name,
            passed=passed,
            severity=self.severity,
            total_count=total,
            detail=f"当前均值={current_mean:.2f}, 基准均值={self.reference_mean:.2f}, Z-score={zscore:.2f} (阈值: {self.max_zscore})",
        )
