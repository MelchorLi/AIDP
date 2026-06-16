"""
DWD/DWS/ADS 层 SQL 执行器

按依赖顺序执行 SQL 转换脚本，使用 Jinja2 模板参数化。
支持事务边界控制和失败重试。
"""

import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from jinja2 import Template
from pydantic import BaseModel

from common.logger import logger
from common.utils.db_connectors import get_postgres_session_ctx
from common.utils.metrics import etl_duration_seconds, etl_records_processed


class SQLTransformTask(BaseModel):
    """单个 SQL 转换任务"""
    name: str  # 任务名称，如 "dwd_store_daily_summary"
    sql_file: str  # SQL 文件路径 (相对 processing/sql/)
    depends_on: list[str] = []  # 依赖的前置任务名称
    table_name: str = ""  # 目标表名


class LayerExecutor:
    """
    数据仓库分层执行器

    按 DWD → DWS → ADS 的依赖顺序执行 SQL 转换。
    使用 Jinja2 模板参数化 {{ execution_date }}, {{ batch_id }} 等变量。
    """

    def __init__(self, sql_dir: str = ""):
        if not sql_dir:
            sql_dir = str(Path(__file__).parent / "sql")
        self.sql_dir = Path(sql_dir)
        self._tasks: list[SQLTransformTask] = []
        self._completed: set[str] = set()

    def register_task(self, task: SQLTransformTask) -> None:
        """注册一个转换任务"""
        self._tasks.append(task)

    def _get_execution_order(self) -> list[SQLTransformTask]:
        """根据依赖关系计算拓扑排序的执行顺序"""
        task_map = {t.name: t for t in self._tasks}
        in_degree = {t.name: len(t.depends_on) for t in self._tasks}
        ready = [t for t in self._tasks if in_degree[t.name] == 0]
        order = []

        while ready:
            task = ready.pop(0)
            order.append(task)
            # 更新依赖此任务的其他任务
            for other in self._tasks:
                if task.name in other.depends_on:
                    in_degree[other.name] -= 1
                    if in_degree[other.name] == 0:
                        ready.append(other)

        if len(order) != len(self._tasks):
            remaining = [t.name for t in self._tasks if t.name not in {o.name for o in order}]
            raise ValueError(f"存在循环依赖，无法排序。剩余任务: {remaining}")

        return order

    def _render_sql(self, sql_template: str, context: dict[str, Any]) -> str:
        """使用 Jinja2 渲染 SQL 模板"""
        template = Template(sql_template)
        return template.render(**context)

    async def execute_task(
        self,
        task: SQLTransformTask,
        execution_date: date,
        batch_id: str,
        dry_run: bool = False,
    ) -> dict:
        """
        执行单个 SQL 转换任务

        Args:
            task: 转换任务定义
            execution_date: 执行日期 (通常为 T-1)
            batch_id: 批次 ID
            dry_run: 是否仅打印 SQL 不执行

        Returns:
            执行结果摘要
        """
        import time
        start_time = time.time()

        sql_path = self.sql_dir / task.sql_file
        if not sql_path.exists():
            raise FileNotFoundError(f"SQL 文件不存在: {sql_path}")

        with open(sql_path, "r", encoding="utf-8") as f:
            sql_template = f.read()

        # 渲染 Jinja2 模板
        rendered_sql = self._render_sql(sql_template, {
            "execution_date": execution_date,
            "batch_id": batch_id,
            "current_date": date.today(),
        })

        if dry_run:
            logger.info(f"[DRY RUN] {task.name}:\n{rendered_sql[:500]}")
            return {"task": task.name, "status": "dry_run", "rows_affected": 0}

        # 执行 SQL
        async with get_postgres_session_ctx() as session:
            from sqlalchemy import text
            result = await session.execute(text(rendered_sql))
            rows_affected = result.rowcount

        elapsed = time.time() - start_time
        etl_duration_seconds.labels(task_name=task.name).observe(elapsed)
        etl_records_processed.labels(
            source=f"sql_{task.name}",
            target_table=task.table_name,
            status="success",
        ).inc(rows_affected)

        logger.info(
            f"SQL 任务完成: {task.name}",
            extra={
                "extra_task": task.name,
                "extra_table": task.table_name,
                "extra_rows": rows_affected,
                "extra_elapsed": round(elapsed, 2),
            },
        )

        return {
            "task": task.name,
            "status": "success",
            "rows_affected": rows_affected,
            "elapsed_seconds": round(elapsed, 2),
        }

    async def run_layer(
        self,
        layer: str,
        execution_date: date,
        batch_id: str = "",
        dry_run: bool = False,
    ) -> list[dict]:
        """
        执行指定层的所有任务 (按依赖顺序)

        Args:
            layer: 层名 (dwd / dws / ads)
            execution_date: 执行日期
            batch_id: 批次 ID
            dry_run: 是否仅预览

        Returns:
            所有任务的执行结果列表
        """
        import uuid

        if not batch_id:
            batch_id = uuid.uuid4().hex[:12]

        # 过滤出该层的任务
        layer_tasks = [
            t for t in self._get_execution_order()
            if t.sql_file.startswith(layer)
        ]

        if not layer_tasks:
            logger.warning(f"层 {layer} 没有注册任务")
            return []

        logger.info(
            f"开始执行 {layer} 层 ({len(layer_tasks)} 个任务)",
            extra={"extra_layer": layer, "extra_batch_id": batch_id},
        )

        results = []
        failed = False

        for task in layer_tasks:
            try:
                result = await self.execute_task(task, execution_date, batch_id, dry_run)
                results.append(result)
                self._completed.add(task.name)
            except Exception as e:
                logger.error(
                    f"任务失败: {task.name}",
                    extra={"extra_task": task.name, "extra_error": str(e)},
                )
                results.append({
                    "task": task.name,
                    "status": "failed",
                    "error": str(e),
                })
                failed = True
                # DWD 层失败不阻断后续任务 (不同表之间独立)
                if layer != "dwd":
                    break

        if failed:
            logger.error(
                f"{layer} 层执行失败: {sum(1 for r in results if r['status'] == 'failed')} 个任务失败"
            )
        else:
            logger.info(f"{layer} 层执行完成: {len(results)} 个任务全部成功")

        return results

    async def run_all(
        self,
        execution_date: date | None = None,
        batch_id: str = "",
        dry_run: bool = False,
    ) -> dict[str, list[dict]]:
        """
        全量执行 DWD → DWS → ADS

        Args:
            execution_date: 执行日期，默认昨天
            batch_id: 批次 ID
            dry_run: 是否仅预览

        Returns:
            各层执行结果
        """
        if execution_date is None:
            from datetime import timedelta
            execution_date = date.today() - timedelta(days=1)

        results = {}
        for layer in ["dwd", "dws", "ads"]:
            layer_results = await self.run_layer(layer, execution_date, batch_id, dry_run)
            results[layer] = layer_results
            # 如果某层全部失败，停止后续层
            if all(r["status"] == "failed" for r in layer_results):
                logger.error(f"层 {layer} 全部失败，停止后续层")
                break

        return results


# ── 预定义的任务注册 ──

def create_default_executor() -> LayerExecutor:
    """创建预配置的执行器，注册所有 DWD/DWS/ADS 任务"""
    executor = LayerExecutor()

    # DWD 层
    executor.register_task(SQLTransformTask(
        name="dwd_store_daily_summary",
        sql_file="dwd_store_daily_summary.sql",
        table_name="dwd.store_daily_summary",
    ))
    executor.register_task(SQLTransformTask(
        name="dwd_competitor_pricing_daily",
        sql_file="dwd_competitor_pricing_daily.sql",
        table_name="dwd.competitor_pricing_daily",
    ))
    executor.register_task(SQLTransformTask(
        name="dwd_competitor_store_snapshot",
        sql_file="dwd_competitor_store_snapshot.sql",
        table_name="dwd.competitor_store_snapshot",
    ))
    executor.register_task(SQLTransformTask(
        name="dwd_traffic_enriched",
        sql_file="dwd_traffic_enriched.sql",
        table_name="dwd.traffic_enriched",
    ))
    executor.register_task(SQLTransformTask(
        name="dwd_benchmark_normalized",
        sql_file="dwd_benchmark_normalized.sql",
        table_name="dwd.industry_benchmark",
    ))

    # DWS 层 (依赖 DWD)
    executor.register_task(SQLTransformTask(
        name="dws_store_health_metrics",
        sql_file="dws_store_health_metrics.sql",
        depends_on=["dwd_store_daily_summary", "dwd_traffic_enriched"],
        table_name="dws.store_health_metrics",
    ))
    executor.register_task(SQLTransformTask(
        name="dws_competitor_pricing_summary",
        sql_file="dws_competitor_pricing_summary.sql",
        depends_on=["dwd_competitor_pricing_daily"],
        table_name="dws.competitor_pricing_summary",
    ))
    executor.register_task(SQLTransformTask(
        name="dws_region_competitive_landscape",
        sql_file="dws_region_competitive_landscape.sql",
        depends_on=["dwd_competitor_store_snapshot", "dwd_store_daily_summary"],
        table_name="dws.region_competitive_landscape",
    ))
    executor.register_task(SQLTransformTask(
        name="dws_product_price_elasticity",
        sql_file="dws_product_price_elasticity.sql",
        depends_on=["dwd_store_daily_summary", "dwd_competitor_pricing_daily"],
        table_name="dws.product_price_elasticity",
    ))

    # ADS 层 (依赖 DWS)
    executor.register_task(SQLTransformTask(
        name="ads_competitor_alert_input",
        sql_file="ads_competitor_alert_input.sql",
        depends_on=["dws_competitor_pricing_summary", "dws_region_competitive_landscape"],
        table_name="ads.competitor_alert_input",
    ))
    executor.register_task(SQLTransformTask(
        name="ads_store_health_input",
        sql_file="ads_store_health_input.sql",
        depends_on=["dws_store_health_metrics", "dws_region_competitive_landscape"],
        table_name="ads.store_health_input",
    ))

    return executor
