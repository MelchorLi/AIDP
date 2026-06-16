"""
common.models 单元测试
"""

import pytest
from pydantic import ValidationError

from common.models import (
    GeoPoint,
    HealthDiagnosisResult,
    HealthDimensions,
    PaginatedResponse,
    Pagination,
    TimeRange,
)


class TestGeoPoint:
    """地理坐标模型测试"""

    def test_valid_coordinates(self):
        p = GeoPoint(longitude=120.15, latitude=30.28)
        assert p.longitude == 120.15
        assert p.latitude == 30.28

    def test_invalid_longitude(self):
        with pytest.raises(ValidationError):
            GeoPoint(longitude=200, latitude=30)

    def test_invalid_latitude(self):
        with pytest.raises(ValidationError):
            GeoPoint(longitude=120, latitude=100)


class TestPagination:
    """分页模型测试"""

    def test_default_values(self):
        p = Pagination()
        assert p.page == 1
        assert p.page_size == 20

    def test_page_size_limit(self):
        with pytest.raises(ValidationError):
            Pagination(page_size=200)

    def test_page_min_value(self):
        with pytest.raises(ValidationError):
            Pagination(page=0)

    def test_paginated_response(self):
        response = PaginatedResponse[str](
            items=["a", "b", "c"],
            total=10,
            page=1,
            page_size=3,
            total_pages=4,
        )
        assert len(response.items) == 3
        assert response.total == 10


class TestHealthDiagnosis:
    """健康度诊断模型测试"""

    def test_valid_diagnosis(self):
        result = HealthDiagnosisResult(
            store_id="S001",
            health_score=78.5,
            dimensions=HealthDimensions(
                sales_performance=85,
                customer_quality=70,
                operational_efficiency=72,
                competitive_position=65,
                growth_potential=80,
            ),
            issues=[],
            suggestions=["建议加强会员营销"],
        )
        assert result.health_score == 78.5
        assert result.dimensions.sales_performance == 85

    def test_score_range(self):
        """验证评分范围 0-100"""
        with pytest.raises(ValidationError):
            HealthDimensions(
                sales_performance=150,
                customer_quality=70,
                operational_efficiency=72,
                competitive_position=65,
                growth_potential=80,
            )
