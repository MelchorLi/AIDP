"""
模块2: Prompt 模板单元测试
"""

import pytest

from module_02_ai_agent.src.prompt.loader import PromptLoader


class TestPromptLoader:
    """Prompt 模板加载器"""

    def test_load_competitor_monitor_template(self):
        loader = PromptLoader()
        system, human = loader.load(
            "competitor_monitor",
            brands=["星巴克"],
            region="hangzhou_001",
            competitor_pricing="{}",
            store_changes="{}",
            our_sales="{}",
            price_elasticity="{}",
        )
        assert len(system) > 0
        assert len(human) > 0
        assert "竞争情报分析师" in system
        assert "星巴克" in human
        assert "hangzhou_001" in human

    def test_load_health_diagnosis_template(self):
        loader = PromptLoader()
        system, human = loader.load(
            "health_diagnosis",
            store_id="S001",
            store_metrics="{}",
            location_data="{}",
            benchmarks="{}",
            similar_cases="{}",
        )
        assert "零售运营分析师" in system
        assert "S001" in human
        assert "五维度" in system or "评分" in system

    def test_load_procurement_template(self):
        loader = PromptLoader()
        system, human = loader.load(
            "procurement_recommend",
            region="beijing_001",
            analysis_date="2026-06-15",
            procurement_candidates="{}",
            competitor_pricing="{}",
            price_elasticity="{}",
        )
        assert "采购分析师" in system
        assert "beijing_001" in human

    def test_get_version(self):
        loader = PromptLoader()
        version = loader.get_version("competitor_monitor")
        assert version == "1.0.0"

    def test_get_output_schema(self):
        loader = PromptLoader()
        schema = loader.get_output_schema("competitor_monitor")
        assert schema == "CompetitorAlertResponse"

        schema = loader.get_output_schema("health_diagnosis")
        assert schema == "HealthDiagnosisResponse"

    def test_template_not_found(self):
        loader = PromptLoader()
        with pytest.raises(FileNotFoundError):
            loader.load("non_existent_template")

    def test_cache(self):
        """测试模板缓存"""
        loader = PromptLoader()
        # 第一次加载
        loader.load("competitor_monitor", brands=[], region="", competitor_pricing="",
                     store_changes="", our_sales="", price_elasticity="")
        # 第二次应从缓存获取
        assert "competitor_monitor" in loader._cache

        loader.clear_cache()
        assert "competitor_monitor" not in loader._cache
