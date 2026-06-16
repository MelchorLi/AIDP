"""
数据目录服务 API

提供表 Schema 查询、血缘关系、质量规则状态查询。
轻量级数据资产目录 (非 DataHub 替代品)。
"""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from common.models import APIResponse

router = APIRouter()


class TableColumn(BaseModel):
    """表字段信息"""
    name: str
    type: str
    nullable: bool = True
    description: str = ""


class TableSchema(BaseModel):
    """表 Schema"""
    table_name: str
    schema_name: str
    description: str
    columns: list[TableColumn]
    row_count_estimate: int = 0
    last_updated: str = ""


class TableLineage(BaseModel):
    """表血缘"""
    table_name: str
    upstream_tables: list[str]
    downstream_tables: list[str]


class QualityRuleStatus(BaseModel):
    """质量规则状态"""
    check_name: str
    severity: str
    last_run: str
    passed: bool
    failed_count: int


# ── API 端点 ──

@router.get("/tables", response_model=APIResponse[list[TableSchema]])
async def list_tables(
    schema: str = "all",
):
    """
    列出所有数据表

    从 ods.data_catalog_metadata 获取。
    """
    tables = [
        TableSchema(
            table_name="ads.competitor_alert_input",
            schema_name="ads",
            description="竞品告警输入数据 (场景1)",
            columns=[
                TableColumn(name="competitor_brand", type="VARCHAR", description="竞品品牌"),
                TableColumn(name="region_code", type="VARCHAR", description="区域编码"),
                TableColumn(name="price_gap_pct", type="NUMERIC", description="价格差额百分比"),
            ],
        ),
        TableSchema(
            table_name="ads.store_health_input",
            schema_name="ads",
            description="门店健康度诊断输入 (场景2)",
            columns=[
                TableColumn(name="store_id", type="VARCHAR", description="门店ID"),
                TableColumn(name="revenue_30d", type="NUMERIC", description="近30天销售额"),
                TableColumn(name="anomaly_revenue_flag", type="BOOLEAN", description="收入异常标记"),
            ],
        ),
    ]
    return APIResponse(success=True, data=tables)


@router.get("/tables/{table_name}", response_model=APIResponse[TableSchema])
async def get_table_detail(table_name: str):
    """查询单表详情"""
    return APIResponse(
        success=True,
        data=TableSchema(
            table_name=table_name,
            schema_name="ads",
            description="",
            columns=[],
        ),
    )


@router.get("/lineage/{table_name}", response_model=APIResponse[TableLineage])
async def get_table_lineage(table_name: str):
    """查询表血缘关系"""
    return APIResponse(
        success=True,
        data=TableLineage(
            table_name=table_name,
            upstream_tables=[],
            downstream_tables=[],
        ),
    )
