"""
模块2: 评测体系单元测试
"""

import json

import pytest

from module_02_ai_agent.src.eval.metrics import (
    compute_format_compliance,
    compute_llm_as_judge_score,
    compute_must_contain,
    compute_recall_at_k,
    compute_semantic_similarity,
)
from module_02_ai_agent.src.eval.badcase_archive import BadcaseArchiver


class TestSemanticSimilarity:
    """语义相似度"""

    def test_identical_texts(self):
        text = "竞品价格下降导致销售额减少"
        sim = compute_semantic_similarity(text, text)
        assert sim > 0.5  # Jaccard 相似度

    def test_different_texts(self):
        sim = compute_semantic_similarity("竞品价格分析", "门店位置变化")
        assert sim < 1.0

    def test_empty_texts(self):
        assert compute_semantic_similarity("", "something") == 0.0
        assert compute_semantic_similarity("something", "") == 0.0


class TestRecallAtK:
    """Recall@K"""

    def test_perfect_recall(self):
        retrieved = ["商品A", "商品B", "商品C"]
        expected = ["商品A", "商品B"]
        score = compute_recall_at_k(retrieved, expected, k=5)
        assert score == 1.0

    def test_partial_recall(self):
        retrieved = ["商品A", "商品D"]
        expected = ["商品A", "商品B", "商品C"]
        score = compute_recall_at_k(retrieved, expected, k=5)
        assert score == 1.0 / 3.0

    def test_empty_expected(self):
        score = compute_recall_at_k(["a", "b"], [], k=5)
        assert score == 1.0  # 无期望实体，默认通过

    def test_empty_retrieved(self):
        score = compute_recall_at_k([], ["a", "b"], k=5)
        assert score == 0.0

    def test_k_limit(self):
        retrieved = ["商品A", "商品B", "商品C", "商品D", "商品E", "商品F"]
        expected = ["商品F"]  # 排在第 6 位，K=5 时命中不了
        score = compute_recall_at_k(retrieved, expected, k=5)
        assert score == 0.0


class TestLLMAsJudge:
    """LLM-as-Judge 评分"""

    def test_empty_input(self):
        score = compute_llm_as_judge_score({}, {}, {})
        assert 1.0 <= score <= 5.0

    def test_field_match(self):
        response = {"health_score": 80, "dimensions": {}}
        expected = {"health_score": 85, "dimensions": {}, "issues": []}
        score = compute_llm_as_judge_score(response, expected, {})
        assert score >= 3.0  # 部分匹配


class TestFormatCompliance:
    """格式合规"""

    def test_competitor_alert_valid(self):
        output = {
            "alert_level": "高",
            "impact_reason": "竞品降价",
            "suggested_action": "跟降价",
            "affected_stores": ["S001"],
        }
        assert compute_format_compliance(output, "CompetitorAlertResponse") is True

    def test_competitor_alert_invalid(self):
        output = {"alert_level": "高"}  # 缺少其他字段
        assert compute_format_compliance(output, "CompetitorAlertResponse") is False

    def test_health_diagnosis_valid(self):
        output = {
            "health_score": 78.5,
            "dimensions": {},
            "issues": [],
            "suggestions": [],
        }
        assert compute_format_compliance(output, "HealthDiagnosisResponse") is True

    def test_empty_output(self):
        assert compute_format_compliance({}, "CompetitorAlertResponse") is False


class TestMustContain:
    """关键词检查"""

    def test_all_contained(self):
        score = compute_must_contain(
            "竞品降价导致销售下降，建议加强营销",
            keywords=["竞品", "销售", "营销"],
            forbidden=[],
        )
        assert score == 1.0

    def test_partial_contained(self):
        score = compute_must_contain(
            "竞品降价影响不大",
            keywords=["竞品", "门店", "价格"],
            forbidden=[],
        )
        assert score == 2.0 / 3.0

    def test_forbidden_word_present(self):
        score = compute_must_contain(
            "数据包含错误信息",
            keywords=["数据"],
            forbidden=["错误"],
        )
        assert score == 0.5  # 1 passed (must_contain) + 0 failed (forbidden)

    def test_no_keywords(self):
        score = compute_must_contain("任意文本", keywords=[], forbidden=[])
        assert score == 1.0


class TestBadcaseArchiver:
    """Badcase 归档"""

    def test_archive_and_check(self, tmp_path):
        archiver = BadcaseArchiver(archive_dir=str(tmp_path / "badcase_archive"))

        case = {"id": "test_case_001", "input": {}, "expected": {}}
        eval_result = {"similarity": 0.5, "recall_at_5": 0.8, "format_valid": True}

        # 首次归档
        assert archiver.was_previous_badcase("test_case_001") is False
        archiver.archive(case, eval_result)
        assert archiver.was_previous_badcase("test_case_001") is True

    def test_badcase_count(self, tmp_path):
        archiver = BadcaseArchiver(archive_dir=str(tmp_path / "badcase_archive"))
        # 空归档
        assert archiver.get_badcase_count() == 0

    def test_weekly_report(self, tmp_path):
        archiver = BadcaseArchiver(archive_dir=str(tmp_path / "badcase_archive"))
        report = archiver.generate_weekly_report()
        assert "Badcase 周报" in report
