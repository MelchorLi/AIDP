"""
模块3: 知识图谱单元测试
"""

import pytest

from module_03_knowledge_graph.src.ontology.schema import (
    StoreNode,
    CompetitorBrandNode,
    CompetitorStoreNode,
    BusinessDistrictNode,
    DiagnosisCaseNode,
    PriceElasticityNode,
    CompetesWith,
    LocatedIn,
    SimilarCase,
)


class TestKGNodeModels:
    """KG 节点模型"""

    def test_store_node(self):
        node = StoreNode(
            store_id="S001",
            store_name="杭州旗舰店",
            region_code="hangzhou_001",
            longitude=120.15,
            latitude=30.28,
        )
        assert node.store_id == "S001"
        assert node.status == "open"

    def test_competitor_brand(self):
        node = CompetitorBrandNode(
            brand_id="B001",
            brand_name="星巴克",
            category="coffee",
            parent_company="Starbucks Corp",
        )
        assert node.category == "coffee"

    def test_competitor_store(self):
        node = CompetitorStoreNode(
            store_id="CS001",
            store_name="星巴克-西湖店",
            brand_id="B001",
            longitude=120.16,
            latitude=30.29,
        )
        assert node.brand_id == "B001"

    def test_business_district(self):
        node = BusinessDistrictNode(
            district_id="D001",
            name="西湖商圈",
            region_code="hangzhou_001",
            center_longitude=120.15,
            center_latitude=30.28,
            radius_km=2.0,
        )
        assert node.radius_km == 2.0

    def test_diagnosis_case(self):
        node = DiagnosisCaseNode(
            case_id="CASE_20260601_S001",
            store_id="S001",
            health_score=78.5,
            dimensions={"sales_performance": 85},
            issues=[],
            suggestions=["加强营销"],
        )
        assert node.health_score == 78.5

    def test_price_elasticity(self):
        node = PriceElasticityNode(
            record_id="elasticity_hangzhou_coffee_202606",
            product_category="coffee",
            region_code="hangzhou_001",
            period_month="2026-06",
            elasticity_coefficient=-1.5,  # 负值表示价格上升需求下降
            confidence_score=0.85,
        )
        assert node.elasticity_coefficient == -1.5
        assert node.confidence_score >= 0.7


class TestKGRelationships:
    """KG 关系模型"""

    def test_competes_with(self):
        rel = CompetesWith(
            from_node_id="S001",
            to_node_id="CS001",
            distance_km=0.5,
            overlap_products=15,
            competitive_intensity=0.8,
        )
        assert rel.relationship_type == "COMPETES_WITH"
        assert rel.distance_km == 0.5
        assert 0 <= rel.competitive_intensity <= 1

    def test_located_in(self):
        rel = LocatedIn(
            from_node_id="S001",
            to_node_id="D001",
            distance_from_center_m=500,
        )
        assert rel.relationship_type == "LOCATED_IN"
        assert rel.distance_from_center_m == 500

    def test_similar_case(self):
        rel = SimilarCase(
            from_node_id="CASE_001",
            to_node_id="CASE_005",
            similarity_score=0.92,
            shared_symptom_count=3,
        )
        assert rel.similarity_score == 0.92
