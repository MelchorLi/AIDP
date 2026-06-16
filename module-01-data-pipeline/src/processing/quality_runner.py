"""
数据质量执行引擎

批量执行质量检查规则，记录失败记录到质量日志表，上报 Prometheus 指标。
"""

from typing import Any

import pandas as pd
from pydantic import BaseModel, Field

from common.logger import logger
from common.utils.metrics import (
    data_quality_check_total,
    data_quality_failures_total,
    etl_duration_seconds,
)


class BatchQualityResult(BaseModel):
    """批量质量检查结果"""
    table_name: str
    batch_id: str
    total_checks: int = 0
    passed: int = 0
    failed: int = 0
    warning_count: int = 0
    failed_checks: list[dict] = Field(default_factory=list)
    duration_seconds: float = 0

    def has_errors(self) -> bool:
        """是否有阻断级错误"""
        return any(
            c.get("severity") == "error" and not c.get("passed", False)
            for c in self.failed_checks
        )

    def has_warnings(self) -> bool:
        """是否有告警"""
        return any(
            c.get("severity") == "warn" and not c.get("passed", False)
            for c in self.failed_checks
        )


class QualityRunner:
    """
    数据质量执行引擎

    用法:
        runner = QualityRunner("ods.enterprise_sales_daily", batch_id)
        result = await runner.run_checks(df, checks)
    """

    def __init__(self, table_name: str, batch_id: str):
        self.table_name = table_name
        self.batch_id = batch_id

    async def run_checks(
        self,
        df: pd.DataFrame,
        checks: list,
    ) -> BatchQualityResult:
        """批量执行质量检查"""
        import time
        start_time = time.time()

        result = BatchQualityResult(
            table_name=self.table_name,
            batch_id=self.batch_id,
            total_checks=len(checks),
        )

        for check in checks:
            try:
                check_result = check.execute(df)

                # 记录 Prometheus 指标
                metric_result = "pass" if check_result.passed else "fail"
                data_quality_check_total.labels(
                    table=self.table_name,
                    check_name=check.name,
                    result=metric_result,
                ).inc()

                if check_result.passed:
                    result.passed += 1
                else:
                    result.failed += 1
                    if check_result.severity == "warn":
                        result.warning_count += 1

                    # 记录失败
                    data_quality_failures_total.labels(
                        table=self.table_name,
                        check_name=check.name,
                        severity=check_result.severity,
                    ).inc(check_result.failed_count)

                    result.failed_checks.append(check_result.model_dump())

                    logger.warning(
                        f"质量检查失败: {check.name}",
                        extra={
                            "extra_table": self.table_name,
                            "extra_check": check.name,
                            "extra_severity": check_result.severity,
                            "extra_failed": check_result.failed_count,
                            "extra_detail": check_result.detail,
                        },
                    )

            except Exception as e:
                # 检查本身执行异常
                data_quality_check_total.labels(
                    table=self.table_name,
                    check_name=check.name,
                    result="error",
                ).inc()
                result.failed += 1
                logger.error(
                    f"质量检查执行异常: {check.name}",
                    extra={"extra_error": str(e)},
                )

        elapsed = time.time() - start_time
        result.duration_seconds = round(elapsed, 2)
        etl_duration_seconds.labels(task_name=f"quality_{self.table_name}").observe(elapsed)

        return result

    async def log_failures_to_db(self, result: BatchQualityResult) -> None:
        """将失败记录写入质量日志表 ods.data_quality_failure_log"""
        if not result.failed_checks:
            return

        from common.utils.db_connectors import get_postgres_session_ctx
        from sqlalchemy import text

        try:
            async with get_postgres_session_ctx() as session:
                for check in result.failed_checks:
                    await session.execute(
                        text("""
                            INSERT INTO ods.data_quality_failure_log
                                (batch_id, table_name, check_name, check_type, severity, failed_count, detail)
                            VALUES
                                (:batch_id, :table_name, :check_name, :check_type, :severity, :failed_count, :detail)
                        """),
                        {
                            "batch_id": self.batch_id,
                            "table_name": self.table_name,
                            "check_name": check.get("check_name", ""),
                            "check_type": check.get("severity", "error"),
                            "severity": check.get("severity", "error"),
                            "failed_count": check.get("failed_count", 0),
                            "detail": check.get("detail", ""),
                        },
                    )
                await session.commit()
        except Exception as e:
            logger.error(f"写入质量日志失败: {e}")
