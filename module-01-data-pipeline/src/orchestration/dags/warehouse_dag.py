"""
数仓分层转换 Airflow DAG

每日在 ODS 采集完成后执行 DWD → DWS → ADS 转换。
依赖链: ODS 采集完成 → DWD → DWS → ADS
SLA: DWD 06:00, DWS 07:00, ADS 08:00 (UTC)
"""

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.operators.empty import EmptyOperator
from airflow.sensors.external_task import ExternalTaskSensor
from airflow.utils.trigger_rule import TriggerRule

from module_01_data_pipeline.src.processing.dwd_executor import create_default_executor

default_args = {
    "owner": "data-pipeline",
    "depends_on_past": True,
    "email_on_failure": True,
    "email_on_retry": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=10),
    "start_date": datetime(2026, 1, 1),
    "execution_timeout": timedelta(hours=2),
}

with DAG(
    dag_id="warehouse_daily_build",
    default_args=default_args,
    description="每日数仓分层构建 (DWD → DWS → ADS)",
    schedule_trigger="0 4 * * *",  # 04:00 UTC, 等 ODS 采集完成
    catchup=False,
    max_active_runs=1,
    tags=["warehouse", "daily", "critical"],
) as dag:

    start = EmptyOperator(task_id="start")
    complete = EmptyOperator(task_id="complete", trigger_rule=TriggerRule.ALL_DONE)

    # ── 等待 ODS 采集完成 ──
    wait_enterprise = ExternalTaskSensor(
        task_id="wait_enterprise_ingestion",
        external_dag_id="enterprise_daily_ingestion",
        external_task_id="complete",
        timeout=3600,  # 最多等 1 小时
        poke_interval=60,
        mode="reschedule",
    )
    wait_location = ExternalTaskSensor(
        task_id="wait_location_ingestion",
        external_dag_id="location_daily_ingestion",
        external_task_id="complete",
        timeout=3600,
        poke_interval=60,
        mode="reschedule",
    )
    wait_external = ExternalTaskSensor(
        task_id="wait_external_ingestion",
        external_dag_id="external_hourly_ingestion",
        external_task_id="complete",
        timeout=1800,
        poke_interval=60,
        mode="reschedule",
    )

    # ── DWD 层 ──
    async def _run_dwd_layer(**context):
        executor = create_default_executor()
        await executor.run_layer("dwd", context["execution_date"])

    run_dwd = PythonOperator(
        task_id="run_dwd_layer",
        python_callable=_run_dwd_layer,
        sla=timedelta(hours=2),  # 必须在 06:00 UTC 前完成
    )

    # ── DWS 层 ──
    async def _run_dws_layer(**context):
        executor = create_default_executor()
        await executor.run_layer("dws", context["execution_date"])

    run_dws = PythonOperator(
        task_id="run_dws_layer",
        python_callable=_run_dws_layer,
        sla=timedelta(hours=3),  # 必须在 07:00 UTC 前完成
    )

    # ── ADS 层 ──
    async def _run_ads_layer(**context):
        executor = create_default_executor()
        await executor.run_layer("ads", context["execution_date"])

    run_ads = PythonOperator(
        task_id="run_ads_layer",
        python_callable=_run_ads_layer,
        sla=timedelta(hours=4),  # 必须在 08:00 UTC 前完成
    )

    # ── 依赖链 ──
    start >> [wait_enterprise, wait_location, wait_external] >> run_dwd
    run_dwd >> run_dws
    run_dws >> run_ads
    run_ads >> complete
