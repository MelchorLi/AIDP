"""
数据采集 Airflow DAG

每日从三大数据源采集数据到 ODS 层:
  - enterprise_daily_ingestion: 02:00 UTC, 企业数据增量
  - location_daily_ingestion: 03:00 UTC, 位置数据 API 拉取
  - external_hourly_ingestion: 每小时, 竞品价格 (时效性高)
  - full_refresh_weekly: 周日 04:00 UTC, 全量刷新
"""

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.operators.empty import EmptyOperator
from airflow.utils.trigger_rule import TriggerRule

from module_01_data_pipeline.src.ingestion.enterprise import (
    StoreIngestor,
    SalesDailyIngestor,
    InventoryIngestor,
    CustomerProfileIngestor,
    PromotionIngestor,
)
from module_01_data_pipeline.src.ingestion.location import (
    StorePOIIngestor,
    TrafficIngestor,
    CompetitorPOIIngestor,
    CatchmentProfileIngestor,
)
from module_01_data_pipeline.src.ingestion.external import (
    CompetitorPricingIngestor,
    IndustryBenchmarkIngestor,
    SocialSentimentIngestor,
)

# ── 默认参数 ──

default_args = {
    "owner": "data-pipeline",
    "depends_on_past": False,
    "email_on_failure": True,
    "email_on_retry": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "start_date": datetime(2026, 1, 1),
}

# ═══════════════════════════════════════════════════════════
# DAG 1: 企业数据每日采集 (02:00 UTC)
# ═══════════════════════════════════════════════════════════

with DAG(
    dag_id="enterprise_daily_ingestion",
    default_args=default_args,
    description="企业数据每日增量采集",
    schedule_trigger="0 2 * * *",
    catchup=False,
    max_active_runs=1,
    tags=["enterprise", "daily"],
) as enterprise_dag:

    start = EmptyOperator(task_id="start")
    complete = EmptyOperator(task_id="complete", trigger_rule=TriggerRule.ALL_DONE)

    async def _run_store_ingestion(**context):
        ingestor = StoreIngestor()
        await ingestor.run()

    async def _run_sales_ingestion(**context):
        ingestor = SalesDailyIngestor()
        await ingestor.run(execution_date=context["execution_date"])

    async def _run_inventory_ingestion(**context):
        ingestor = InventoryIngestor()
        await ingestor.run()

    async def _run_customer_ingestion(**context):
        ingestor = CustomerProfileIngestor()
        await ingestor.run()

    async def _run_promotion_ingestion(**context):
        ingestor = PromotionIngestor()
        await ingestor.run()

    # 并行任务 (企业数据源之间无依赖)
    t_store = PythonOperator(task_id="ingest_store", python_callable=_run_store_ingestion)
    t_sales = PythonOperator(task_id="ingest_sales", python_callable=_run_sales_ingestion)
    t_inventory = PythonOperator(task_id="ingest_inventory", python_callable=_run_inventory_ingestion)
    t_customer = PythonOperator(task_id="ingest_customer", python_callable=_run_customer_ingestion)
    t_promotion = PythonOperator(task_id="ingest_promotion", python_callable=_run_promotion_ingestion)

    start >> [t_store, t_sales, t_inventory, t_customer, t_promotion] >> complete

# ═══════════════════════════════════════════════════════════
# DAG 2: 位置数据每日采集 (03:00 UTC)
# ═══════════════════════════════════════════════════════════

with DAG(
    dag_id="location_daily_ingestion",
    default_args=default_args,
    description="位置数据每日采集 (LBS API)",
    schedule_trigger="0 3 * * *",
    catchup=False,
    max_active_runs=1,
    tags=["location", "daily"],
) as location_dag:

    start = EmptyOperator(task_id="start")
    complete = EmptyOperator(task_id="complete", trigger_rule=TriggerRule.ALL_DONE)

    async def _run_poi_ingestion(**context):
        ingestor = StorePOIIngestor()
        await ingestor.run()

    async def _run_traffic_ingestion(**context):
        ingestor = TrafficIngestor()
        await ingestor.run(date=context["execution_date"].date() - timedelta(days=1))

    async def _run_competitor_poi(**context):
        ingestor = CompetitorPOIIngestor()
        await ingestor.run()

    async def _run_catchment(**context):
        ingestor = CatchmentProfileIngestor()
        await ingestor.run()

    t_poi = PythonOperator(task_id="ingest_store_poi", python_callable=_run_poi_ingestion)
    t_traffic = PythonOperator(task_id="ingest_traffic", python_callable=_run_traffic_ingestion)
    t_competitor = PythonOperator(task_id="ingest_competitor_poi", python_callable=_run_competitor_poi)
    t_catchment = PythonOperator(task_id="ingest_catchment", python_callable=_run_catchment)

    start >> [t_poi, t_traffic, t_competitor, t_catchment] >> complete

# ═══════════════════════════════════════════════════════════
# DAG 3: 域外数据每小时采集 (竞品价格时效性高)
# ═══════════════════════════════════════════════════════════

with DAG(
    dag_id="external_hourly_ingestion",
    default_args=default_args,
    description="域外数据每小时采集 (竞品价格+舆情)",
    schedule_trigger="0 * * * *",
    catchup=False,
    max_active_runs=1,
    tags=["external", "hourly"],
) as external_dag:

    start = EmptyOperator(task_id="start")
    complete = EmptyOperator(task_id="complete", trigger_rule=TriggerRule.ALL_DONE)

    async def _run_competitor_pricing(**context):
        ingestor = CompetitorPricingIngestor()
        await ingestor.run()

    async def _run_social_sentiment(**context):
        ingestor = SocialSentimentIngestor()
        await ingestor.run()

    t_pricing = PythonOperator(task_id="ingest_pricing", python_callable=_run_competitor_pricing)
    t_sentiment = PythonOperator(task_id="ingest_sentiment", python_callable=_run_social_sentiment)

    start >> [t_pricing, t_sentiment] >> complete

# ═══════════════════════════════════════════════════════════
# DAG 4: 每周全量刷新 (周日 04:00 UTC)
# ═══════════════════════════════════════════════════════════

with DAG(
    dag_id="full_refresh_weekly",
    default_args=default_args,
    description="每周全量刷新所有 ODS 表",
    # 每周日凌晨 4 点
    schedule_trigger="0 4 * * 0",
    catchup=False,
    max_active_runs=1,
    tags=["full-refresh", "weekly"],
) as full_refresh_dag:

    start = EmptyOperator(task_id="start")
    complete = EmptyOperator(task_id="complete", trigger_rule=TriggerRule.ALL_DONE)

    # 全量刷新 DAG (execution_date 在 context 中)
    # 生产环境: truncate ODS 表后重新全量拉取
    async def _run_full_refresh_enterprise(**context):
        for ingestor_cls in [StoreIngestor, SalesDailyIngestor, InventoryIngestor,
                              CustomerProfileIngestor, PromotionIngestor]:
            ingestor = ingestor_cls()
            ingestor.mode = "full"
            await ingestor.run()

    async def _run_full_refresh_location(**context):
        for ingestor_cls in [StorePOIIngestor, TrafficIngestor,
                              CompetitorPOIIngestor, CatchmentProfileIngestor]:
            ingestor = ingestor_cls()
            await ingestor.run()

    async def _run_full_refresh_external(**context):
        for ingestor_cls in [CompetitorPricingIngestor, IndustryBenchmarkIngestor,
                              SocialSentimentIngestor]:
            ingestor = ingestor_cls()
            await ingestor.run()

    t_enterprise = PythonOperator(task_id="full_refresh_enterprise", python_callable=_run_full_refresh_enterprise)
    t_location = PythonOperator(task_id="full_refresh_location", python_callable=_run_full_refresh_location)
    t_external = PythonOperator(task_id="full_refresh_external", python_callable=_run_full_refresh_external)

    start >> [t_enterprise, t_location, t_external] >> complete
