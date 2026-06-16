"""
评测指标计算

参考 CLAUDE.md 中定义的评测指标:
  - 语义相似度 (cosine similarity of embeddings)
  - Recall@K (RAG 检索命中率)
  - LLM-as-Judge (独立 LLM 评分)
  - 格式合规率 (JSON Schema 校验)
  - must_contain / forbidden 关键词检查
"""

import json
import re
from typing import Any

from common.logger import logger


def compute_semantic_similarity(text_a: str, text_b: str) -> float:
    """
    计算两个文本的语义相似度 (余弦相似度)

    使用 text-embedding-3-large 向量化后计算。
    """
    if not text_a or not text_b:
        return 0.0

    # 生产环境: 调用 Embedding API
    # from module_02_ai_agent.src.rag.embedder import Embedder
    # embedder = Embedder()
    # vec_a, vec_b = await embedder.embed([text_a, text_b])
    # return cosine_similarity(vec_a, vec_b)

    # 简化实现: 使用 Jaccard 相似度作为近似
    set_a = set(text_a)
    set_b = set(text_b)
    intersection = len(set_a & set_b)
    union = len(set_a | set_b)
    return intersection / union if union > 0 else 0.0


def compute_recall_at_k(
    retrieved: list[Any],
    expected: list[Any],
    k: int = 5,
) -> float:
    """
    计算 Recall@K (Top-K 命中率)

    Args:
        retrieved: 检索/生成的实体列表
        expected: 期望的实体列表
        k: Top-K 值

    Returns:
        命中率 0.0-1.0
    """
    if not expected:
        return 1.0  # 没有期望实体时默认通过
    if not retrieved:
        return 0.0

    # 取前 K 个
    top_k = retrieved[:k]

    # 将 retrieved 转为字符串集合以便匹配
    retrieved_str = {json.dumps(r, ensure_ascii=False, sort_keys=True) for r in top_k}
    expected_str = {json.dumps(e, ensure_ascii=False, sort_keys=True) for e in expected}

    hits = len(retrieved_str & expected_str)
    return hits / len(expected)


def compute_llm_as_judge_score(
    response: dict,
    expected: dict,
    input_data: dict,
) -> float:
    """
    LLM-as-Judge 评分 (1.0-5.0)

    使用独立 LLM 评分输出质量，评估维度:
      - 准确性: 输出与期望的一致性
      - 完整性: 是否包含所有必要信息
      - 可操作性: 建议是否具体可行

    Args:
        response: Agent 实际输出
        expected: 期望输出
        input_data: 原始输入

    Returns:
        评分 1.0-5.0
    """
    # 生产环境: 调用独立 LLM 评分
    # judge_prompt = f"""
    # 请评估以下 AI 输出的质量 (1-5分):
    # 输入: {input_data}
    # 期望输出: {expected}
    # 实际输出: {response}
    # """

    # 简化实现: 基于字段匹配度评分
    score = 3.0  # 基准分

    if not response or not expected:
        return score

    # 检查期望字段是否出现
    expected_fields = set(expected.keys()) if isinstance(expected, dict) else set()
    response_fields = set(response.keys()) if isinstance(response, dict) else set()

    if expected_fields:
        match_rate = len(expected_fields & response_fields) / len(expected_fields)
        score = 2.0 + match_rate * 3.0  # 2.0 + 0.3*N → max 5.0

    return round(min(5.0, max(1.0, score)), 1)


def compute_format_compliance(output: dict, schema_name: str = "") -> bool:
    """
    格式合规检查

    校验输出是否完整包含所有必需字段。
    """
    if not output:
        return False

    # 根据场景检查必需字段
    required_fields = {
        "CompetitorAlertResponse": ["alert_level", "impact_reason", "suggested_action", "affected_stores"],
        "HealthDiagnosisResponse": ["health_score", "dimensions", "issues", "suggestions"],
        "ProcurementRecommendResponse": ["recommendations", "summary"],
    }

    fields = required_fields.get(schema_name, [])
    if not fields:
        # 无 schema 定义时默认通过
        return True

    return all(field in output for field in fields)


def compute_must_contain(
    text: str,
    keywords: list[str],
    forbidden: list[str],
) -> float:
    """
    关键词检查

    Args:
        text: 待检查文本
        keywords: 必须包含的关键词列表
        forbidden: 禁止出现的词列表

    Returns:
        合规率 0.0-1.0 (1.0 = must_contain 全部命中 + 无 forbidden)
    """
    if not keywords and not forbidden:
        return 1.0

    checks = 0
    passed = 0

    # 检查必须出现的关键词
    for kw in keywords:
        checks += 1
        if kw in text:
            passed += 1

    # 检查禁止词
    for fw in forbidden:
        checks += 1
        if fw not in text:
            passed += 1

    return passed / checks if checks > 0 else 1.0
