"""
数据采集抽象基类

定义统一的数据采集流程: extract → validate → load → quality_check
所有数据源采集器继承此基类，实现各自的采集逻辑。
"""

import hashlib
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field

from common.errors import DataIngestionError, DataQualityError
from common.logger import get_trace_id, logger


class IngestionMetrics(BaseModel):
    """采集任务运行指标"""
    source: str = ""
    batch_id: str = ""
    records_extracted: int = 0
    records_loaded: int = 0
    records_failed: int = 0
    quality_checks_passed: int = 0
    quality_checks_failed: int = 0
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime | None = None
    duration_seconds: float = 0


class Ingestor(ABC):
    """
    数据采集器抽象基类

    子类必须实现:
      - extract(): 从数据源拉取数据，返回 DataFrame
      - validate_schema(): 校验数据 Schema
      - load_to_ods(): 将数据写入 ODS 层

    可选覆盖:
      - quality_checks(): 返回数据质量检查规则列表
      - pre_extract(): 采集前的准备工作
      - post_load(): 采集后的清理工作
    """

    def __init__(self, source_name: str, table_name: str):
        """
        Args:
            source_name: 数据源名称 (如 "enterprise", "location", "external")
            table_name: 目标 ODS 表名 (如 "ods.enterprise_sales_daily")
        """
        self.source_name = source_name
        self.table_name = table_name
        self.metrics = IngestionMetrics(source=source_name)

    def _generate_batch_id(self) -> str:
        """生成批次 ID —— 用于追踪和回滚"""
        return uuid.uuid4().hex[:12]

    def _compute_row_hash(self, row: pd.Series, key_columns: list[str]) -> str:
        """计算行哈希 —— 用于增量更新检测"""
        content = "|".join(str(row[col]) for col in key_columns if col in row)
        return hashlib.md5(content.encode()).hexdigest()

    @abstractmethod
    async def extract(self, **kwargs) -> pd.DataFrame:
        """从数据源提取数据"""
        ...

    @abstractmethod
    async def validate_schema(self, df: pd.DataFrame) -> pd.DataFrame:
        """校验数据 Schema，返回清洗后的 DataFrame"""
        ...

    @abstractmethod
    async def load_to_ods(self, df: pd.DataFrame, batch_id: str) -> int:
        """将数据写入 ODS 层，返回成功写入的记录数"""
        ...

    async def pre_extract(self) -> None:
        """采集前钩子 —— 子类可覆盖"""
        pass

    async def post_load(self) -> None:
        """采集后钩子 —— 子类可覆盖"""
        pass

    def quality_checks(self) -> list:
        """返回数据质量检查规则 —— 子类可覆盖"""
        return []

    async def run(self, **kwargs) -> IngestionMetrics:
        """
        执行完整的采集流程 (模板方法模式)

        流程: pre_extract → extract → validate_schema → quality_check → load_to_ods → post_load
        每个阶段失败时记录指标并抛出 DataIngestionError。
        """
        batch_id = self._generate_batch_id()
        self.metrics.batch_id = batch_id

        trace_id = get_trace_id()
        logger.info(
            "采集任务开始",
            extra={
                "extra_source": self.source_name,
                "extra_table": self.table_name,
                "extra_batch_id": batch_id,
            },
        )

        try:
            # 1. 采集前准备
            await self.pre_extract()

            # 2. 数据提取
            df = await self.extract(**kwargs)
            self.metrics.records_extracted = len(df)
            logger.info(
                f"数据提取完成: {len(df)} 条",
                extra={"extra_batch_id": batch_id, "extra_count": len(df)},
            )

            if df.empty:
                logger.warning("提取数据为空，跳过后续步骤", extra={"extra_batch_id": batch_id})
                self.metrics.completed_at = datetime.now(timezone.utc)
                return self.metrics

            # 3. Schema 校验 + 清洗
            df = await self.validate_schema(df)

            # 4. 数据质量检查
            await self._run_quality_checks(df, batch_id)

            # 5. 写入 ODS
            loaded = await self.load_to_ods(df, batch_id)
            self.metrics.records_loaded = loaded
            logger.info(
                f"数据写入 ODS 完成: {loaded} 条",
                extra={"extra_batch_id": batch_id, "extra_loaded": loaded},
            )

            # 6. 采集后清理
            await self.post_load()

        except DataQualityError:
            raise
        except Exception as e:
            raise DataIngestionError(
                f"采集任务失败: {self.source_name}.{self.table_name}",
                source=self.source_name,
                details={"batch_id": batch_id, "error": str(e)},
            ) from e

        finally:
            self.metrics.completed_at = datetime.now(timezone.utc)
            self.metrics.duration_seconds = (
                self.metrics.completed_at - self.metrics.started_at
            ).total_seconds()

        return self.metrics

    async def _run_quality_checks(self, df: pd.DataFrame, batch_id: str) -> None:
        """执行数据质量检查"""
        checks = self.quality_checks()
        if not checks:
            return

        from module_01_data_pipeline.src.processing.quality_runner import QualityRunner

        runner = QualityRunner(self.table_name, batch_id)
        result = await runner.run_checks(df, checks)

        self.metrics.quality_checks_passed = result.passed
        self.metrics.quality_checks_failed = result.failed

        if result.has_errors():
            raise DataQualityError(
                f"数据质量检查失败: {self.table_name}",
                table=self.table_name,
                check_name=",".join(r.check_name for r in result.failed_checks),
                details={
                    "batch_id": batch_id,
                    "passed": result.passed,
                    "failed": result.failed,
                },
            )

        if result.has_warnings():
            logger.warning(
                f"数据质量警告: {self.table_name}",
                extra={
                    "extra_warnings": result.warning_count,
                    "extra_batch_id": batch_id,
                },
            )
