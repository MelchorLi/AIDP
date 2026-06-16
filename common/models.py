"""
共享数据模型

跨模块使用的核心数据结构，使用 Pydantic 做数据校验。
禁止使用原生 dict 传递复杂对象。
"""

from datetime import date, datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, Field


# ── 通用模型 ──

class GeoPoint(BaseModel):
    """地理坐标点 (WGS-84)"""
    longitude: float = Field(ge=-180, le=180, description="经度")
    latitude: float = Field(ge=-90, le=90, description="纬度")


class TimeRange(BaseModel):
    """时间范围"""
    start: date | datetime
    end: date | datetime


class Pagination(BaseModel):
    """分页参数"""
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    """分页响应"""
    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int


class APIResponse(BaseModel, Generic[T]):
    """统一 API 响应格式"""
    success: bool = True
    data: T | None = None
    message: str = ""
    trace_id: str = ""


# ── 业务模型 ──

class AlertLevel(str):
    """告警级别"""
    HIGH = "高"
    MEDIUM = "中"
    LOW = "低"


class SeverityLevel(str):
    """严重程度"""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Region(BaseModel):
    """区域"""
    code: str = Field(description="区域编码")
    name: str = Field(description="区域名称")
    parent_code: str | None = Field(default=None, description="上级区域编码")


class CompetitorBrand(BaseModel):
    """竞品品牌"""
    brand_id: str
    brand_name: str
    category: str  # 行业分类，如 "咖啡"、"快时尚"
    is_active: bool = True


class StoreBrief(BaseModel):
    """门店摘要信息"""
    store_id: str
    store_name: str
    region_code: str
    region_name: str
    longitude: float
    latitude: float
    status: Literal["open", "closed", "renovating"]


# ── 健康度诊断模型（场景2）──

class HealthDimensions(BaseModel):
    """经营健康度五维度评分"""
    sales_performance: float = Field(ge=0, le=100, description="销售表现")
    customer_quality: float = Field(ge=0, le=100, description="客流质量")
    operational_efficiency: float = Field(ge=0, le=100, description="运营效率")
    competitive_position: float = Field(ge=0, le=100, description="竞争态势")
    growth_potential: float = Field(ge=0, le=100, description="发展潜力")


class DiagnosisIssue(BaseModel):
    """诊断问题"""
    dimension: str = Field(description="所属维度")
    description: str = Field(description="问题描述")
    severity: Literal["high", "medium", "low"] = Field(description="严重程度")
    benchmark_reference: str | None = Field(default=None, description="行业基准参考")


class HealthDiagnosisResult(BaseModel):
    """经营健康度诊断结果"""
    store_id: str
    health_score: float = Field(ge=0, le=100)
    dimensions: HealthDimensions
    issues: list[DiagnosisIssue]
    suggestions: list[str]
    diagnosis_date: datetime = Field(default_factory=datetime.now)


# ── 竞品监控模型（场景1）──

class AlertEvidence(BaseModel):
    """告警证据"""
    evidence_type: Literal["price_change", "store_change", "sales_impact", "elasticity"]
    description: str
    source_table: str
    value: dict[str, Any]


class CompetitorAlertResult(BaseModel):
    """竞品监控告警结果"""
    alert_level: Literal["高", "中", "低"]
    impact_reason: str = Field(description="影响原因")
    suggested_action: str = Field(description="建议应对措施")
    affected_stores: list[str] = Field(description="受影响门店列表")
    confidence: float = Field(ge=0, le=1, description="置信度")
    evidence: list[AlertEvidence]
    generated_at: datetime = Field(default_factory=datetime.now)
