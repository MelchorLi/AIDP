"""
企业数据采集器

从内部数仓 (ODPS/Hive) 采集企业数据，包括:
  - 门店基础信息 (ods.enterprise_store)
  - 销售日报 (ods.enterprise_sales_daily)
  - 库存数据 (ods.enterprise_inventory)
  - 用户画像 (ods.enterprise_customer_profile)
  - 促销活动 (ods.enterprise_promotion)

支持增量采集 (基于 updated_at 水位线) 和全量采集。
"""

from datetime import date, datetime
from typing import Any

import pandas as pd
from sqlalchemy import text

from common.utils.db_connectors import get_postgres_session_ctx
from module_01_data_pipeline.src.ingestion.base import Ingestor
from module_01_data_pipeline.src.processing.quality import (
    NullCheck,
    RangeCheck,
    UniquenessCheck,
)


class EnterpriseIngestor(Ingestor):
    """企业内部数据采集器"""

    def __init__(
        self,
        table_name: str,
        odps_table: str,
        key_columns: list[str],
        mode: str = "incremental",  # incremental / full
    ):
        super().__init__(source_name="enterprise", table_name=table_name)
        self.odps_table = odps_table
        self.key_columns = key_columns
        self.mode = mode
        self._last_watermark: datetime | None = None

    async def pre_extract(self) -> None:
        """获取上次采集的水位线"""
        if self.mode == "full":
            return

        # 查询 ODS 中该表的最新 updated_at
        try:
            async with get_postgres_session_ctx() as session:
                result = await session.execute(
                    text(
                        f"SELECT MAX(updated_at) FROM {self.table_name}"
                    )
                )
                row = result.scalar()
                if row:
                    self._last_watermark = row
        except Exception:
            # 表可能不存在，首次采集走全量
            self._last_watermark = None

    async def extract(self, **kwargs) -> pd.DataFrame:
        """
        从 ODPS/Hive 采集企业数据

        生产环境通过 ODPS SDK 或 JDBC 连接，此处使用 SQLAlchemy 模拟。
        """
        # 注: 生产环境替换为 ODPS SDK 调用
        # from odps import ODPS
        # o = ODPS(access_id=..., access_key=..., project=...)

        where_clause = "1=1"
        if self.mode == "incremental" and self._last_watermark:
            where_clause = f"updated_at > '{self._last_watermark}'"

        sql = f"SELECT * FROM {self.odps_table} WHERE {where_clause}"

        # 使用 PySpark 处理大数据量表
        if self._is_large_table():
            df = await self._extract_via_spark(sql)
        else:
            df = await self._extract_via_sql(sql)

        return df

    def _is_large_table(self) -> bool:
        """判断是否大表 —— 需要 Spark 处理"""
        large_tables = {
            "ods.enterprise_sales_daily",   # 销售明细 - 大表
            "ods.enterprise_inventory",      # 库存快照 - 大表
        }
        return self.table_name in large_tables

    async def _extract_via_spark(self, sql: str) -> pd.DataFrame:
        """通过 PySpark 提取大表数据"""
        # 注: 生产环境替换为实际 Spark 连接
        # from pyspark.sql import SparkSession
        # spark = SparkSession.builder.appName("enterprise_ingestion").getOrCreate()
        # return spark.sql(sql).toPandas()

        # 开发环境模拟
        return pd.DataFrame()

    async def _extract_via_sql(self, sql: str) -> pd.DataFrame:
        """通过 SQL 提取中小表数据"""
        async with get_postgres_session_ctx() as session:
            result = await session.execute(text(sql))
            rows = result.fetchall()
            if not rows:
                return pd.DataFrame()
            columns = list(result.keys())
            return pd.DataFrame(rows, columns=columns)

    async def validate_schema(self, df: pd.DataFrame) -> pd.DataFrame:
        """校验企业数据 Schema —— 类型转换 + 去重 + 空值处理"""
        if df.empty:
            return df

        # 统一添加 ETL 元数据列
        df["etl_batch_id"] = self.metrics.batch_id
        df["etl_created_at"] = datetime.now()

        # 去除完全重复的行
        if self.key_columns:
            df = df.drop_duplicates(subset=self.key_columns, keep="last")

        # 金额字段统一类型
        money_columns = [
            c for c in df.columns
            if any(kw in c.lower() for kw in ("amount", "price", "cost", "revenue", "margin"))
        ]
        for col in money_columns:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

        return df

    async def load_to_ods(self, df: pd.DataFrame, batch_id: str) -> int:
        """写入 ODS 层 —— UPSERT 模式（存在则更新，不存在则插入）"""
        if df.empty:
            return 0

        async with get_postgres_session_ctx() as session:
            # 使用临时表 + ON CONFLICT 实现 UPSERT
            temp_table = f"_tmp_{self.table_name.replace('.', '_')}_{batch_id}"

            # 写入临时表 (使用 pandas to_sql)
            from sqlalchemy import create_engine
            from common.config import get_settings

            settings = get_settings()
            sync_engine = create_engine(settings.postgres_dsn_sync)
            df.to_sql(temp_table, sync_engine, if_exists="replace", index=False)

            # UPSERT: 合并到目标表
            conflict_clause = ", ".join(self.key_columns) if self.key_columns else "id"
            update_clause = ", ".join(
                f"{col} = EXCLUDED.{col}"
                for col in df.columns
                if col not in self.key_columns and col != "id"
            )

            upsert_sql = f"""
                INSERT INTO {self.table_name}
                SELECT * FROM {temp_table}
                ON CONFLICT ({conflict_clause}) DO UPDATE SET
                    {update_clause},
                    updated_at = NOW()
            """

            await session.execute(text(upsert_sql))

            # 清理临时表
            await session.execute(text(f"DROP TABLE IF EXISTS {temp_table}"))
            await session.commit()

        return len(df)

    def quality_checks(self) -> list:
        """企业数据质量检查规则"""
        checks = []

        # 门店表检查
        if "store" in self.table_name:
            checks.extend([
                NullCheck(column="store_id", max_null_pct=0, severity="error", name="store_id_not_null"),
                UniquenessCheck(columns=["store_id"], severity="error", name="store_id_unique"),
            ])

        # 销售表检查
        if "sales" in self.table_name:
            checks.extend([
                NullCheck(column="store_id", max_null_pct=0, severity="error", name="store_id_not_null"),
                NullCheck(column="sales_amount", max_null_pct=0.01, severity="error", name="sales_amount_not_null"),
                RangeCheck(column="sales_amount", min_value=0, severity="error", name="sales_amount_non_negative"),
                RangeCheck(column="sales_qty", min_value=0, severity="error", name="sales_qty_non_negative"),
            ])

        # 库存表检查
        if "inventory" in self.table_name:
            checks.extend([
                RangeCheck(column="stock_qty", min_value=0, severity="error", name="stock_qty_non_negative"),
                RangeCheck(column="safety_stock", min_value=0, severity="warn", name="safety_stock_non_negative"),
            ])

        return checks


class StoreIngestor(EnterpriseIngestor):
    """门店基础信息采集器"""

    def __init__(self):
        super().__init__(
            table_name="ods.enterprise_store",
            odps_table="dim_store",
            key_columns=["store_id"],
            mode="incremental",
        )


class SalesDailyIngestor(EnterpriseIngestor):
    """销售日报采集器"""

    def __init__(self):
        super().__init__(
            table_name="ods.enterprise_sales_daily",
            odps_table="dwd_sales_daily",
            key_columns=["store_id", "sku_id", "sale_date"],
            mode="incremental",
        )


class InventoryIngestor(EnterpriseIngestor):
    """库存数据采集器"""

    def __init__(self):
        super().__init__(
            table_name="ods.enterprise_inventory",
            odps_table="dwd_inventory_snapshot",
            key_columns=["store_id", "sku_id", "snapshot_date"],
            mode="incremental",
        )


class CustomerProfileIngestor(EnterpriseIngestor):
    """用户画像采集器"""

    def __init__(self):
        super().__init__(
            table_name="ods.enterprise_customer_profile",
            odps_table="dim_customer_profile",
            key_columns=["customer_id"],
            mode="full",  # 用户画像通常全量覆盖
        )


class PromotionIngestor(EnterpriseIngestor):
    """促销活动采集器"""

    def __init__(self):
        super().__init__(
            table_name="ods.enterprise_promotion",
            odps_table="dim_promotion",
            key_columns=["promotion_id"],
            mode="incremental",
        )
