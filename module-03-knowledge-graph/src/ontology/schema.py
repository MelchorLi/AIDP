"""
知识图谱本体 Schema

定义 KG 中所有节点类型和关系类型的 Pydantic 模型。
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# ── 节点类型 ──

class StoreNode(BaseModel):
    """我方门店节点"""
    store_id: str
    store_name: str
    region_code: str
    longitude: float
    latitude: float
    status: str = "open"  # open / closed
    opened_date: Optional[str] = None


class CompetitorBrandNode(BaseModel):
    """竞品品牌节点"""
    brand_id: str
    brand_name: str
    category: str  # coffee / fast_fashion / retail
    parent_company: str = ""


class CompetitorStoreNode(BaseModel):
    """竞品门店节点"""
    store_id: str
    store_name: str
    brand_id: str
    longitude: float
    latitude: float
    status: str = "open"  # open / closed / relocated


class BusinessDistrictNode(BaseModel):
    """商圈节点"""
    district_id: str
    name: str
    region_code: str
    center_longitude: float
    center_latitude: float
    radius_km: float = 1.0
    avg_rent_level: Optional[float] = None


class ProductNode(BaseModel):
    """商品/SKU 节点"""
    product_id: str
    product_name: str
    category: str
    base_price: float = 0.0


class DiagnosisCaseNode(BaseModel):
    """诊断案例节点 (机构记忆)"""
    case_id: str
    store_id: str
    health_score: float
    dimensions: dict  # 五维度评分
    issues: list[dict]
    suggestions: list[str]
    outcome_metrics: dict = Field(default_factory=dict)
    confirmed_date: str = ""


class IndustryBenchmarkNode(BaseModel):
    """行业基准节点"""
    benchmark_id: str
    industry_code: str
    metric_name: str
    metric_value: float
    percentile_p50: float
    report_period: str


class PriceElasticityNode(BaseModel):
    """价格弹性记录节点"""
    record_id: str
    product_category: str
    region_code: str
    period_month: str
    elasticity_coefficient: float
    confidence_score: float


# ── 关系类型 ──

class Relationship(BaseModel):
    """关系基类"""
    from_node_id: str
    to_node_id: str
    relationship_type: str
    properties: dict = Field(default_factory=dict)


class CompetesWith(Relationship):
    """竞争关系: (Store)-[:COMPETES_WITH]->(CompetitorStore)"""
    relationship_type: str = "COMPETES_WITH"
    distance_km: float = 0.0
    overlap_products: int = 0
    competitive_intensity: float = 0.0  # 竞争强度 0-1


class LocatedIn(Relationship):
    """位置关系: (Store)-[:LOCATED_IN]->(BusinessDistrict)"""
    relationship_type: str = "LOCATED_IN"
    distance_from_center_m: float = 0.0


class HasElasticity(Relationship):
    """弹性关系: (Product)-[:HAS_ELASTICITY]->(PriceElasticityNode)"""
    relationship_type: str = "HAS_ELASTICITY"


class SimilarCase(Relationship):
    """相似案例: (DiagnosisCase)-[:SIMILAR_TO]->(DiagnosisCase)"""
    relationship_type: str = "SIMILAR_TO"
    similarity_score: float = 0.0
    shared_symptom_count: int = 0


class BenchmarkedAgainst(Relationship):
    """基准对比: (Store)-[:BENCHMARKED_AGAINST]->(IndustryBenchmarkNode)"""
    relationship_type: str = "BENCHMARKED_AGAINST"
    gap_pct: float = 0.0
    value_percentile: float = 0.0


class Causes(Relationship):
    """因果关系: (MarketEvent/PriceChange)-[:CAUSES]->(SalesChange)"""
    relationship_type: str = "CAUSES"
    causal_strength: float = 0.0
    confidence: float = 0.0
