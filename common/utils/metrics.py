"""
Prometheus 指标埋点

暴露关键指标：QPS、延迟、Token消耗、数据质量。
所有 AI 推理请求记录输入输出（用于 Badcase 分析）。
"""

from typing import Any

from prometheus_client import Counter, Gauge, Histogram

# ── API 指标 ──

api_requests_total = Counter(
    "api_requests_total",
    "API 请求总数",
    ["method", "endpoint", "status_code"],
)

api_request_duration_seconds = Histogram(
    "api_request_duration_seconds",
    "API 请求延迟 (秒)",
    ["method", "endpoint"],
    buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0],
)

# ── AI 推理指标 ──

ai_inference_total = Counter(
    "ai_inference_total",
    "AI 推理请求总数",
    ["scenario", "model", "status"],  # status: success / error
)

ai_inference_duration_seconds = Histogram(
    "ai_inference_duration_seconds",
    "AI 推理延迟 (秒)",
    ["scenario", "model"],
    buckets=[0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0],
)

ai_token_consumed_total = Counter(
    "ai_token_consumed_total",
    "AI Token 消耗总数",
    ["scenario", "model", "token_type"],  # token_type: input / output
)

ai_confidence_score = Histogram(
    "ai_confidence_score",
    "AI 输出置信度分布",
    ["scenario"],
    buckets=[0.1, 0.3, 0.5, 0.7, 0.8, 0.9, 0.95, 0.99],
)

# ── 数据质量指标 ──

data_quality_check_total = Counter(
    "data_quality_check_total",
    "数据质量检查执行次数",
    ["table", "check_name", "result"],  # result: pass / fail / error
)

data_quality_failures_total = Counter(
    "data_quality_failures_total",
    "数据质量检查失败记录数",
    ["table", "check_name", "severity"],  # severity: error / warn
)

# ── 数据处理指标 ──

etl_records_processed = Counter(
    "etl_records_processed",
    "ETL 处理记录数",
    ["source", "target_table", "status"],
)

etl_duration_seconds = Histogram(
    "etl_duration_seconds",
    "ETL 任务耗时 (秒)",
    ["task_name"],
    buckets=[10, 30, 60, 120, 300, 600, 1800, 3600],
)

# ── 知识图谱指标 ──

kg_query_total = Counter(
    "kg_query_total",
    "知识图谱查询次数",
    ["query_type"],
)

kg_query_duration_seconds = Histogram(
    "kg_query_duration_seconds",
    "知识图谱查询延迟 (秒)",
    ["query_type"],
    buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0],
)

# ── HITL (Human-in-the-Loop) 指标 ──

hitl_queue_size = Gauge(
    "hitl_queue_size",
    "HITL 待审核队列长度",
)

hitl_decision_total = Counter(
    "hitl_decision_total",
    "HITL 审核决策数",
    ["scenario", "decision"],  # decision: approved / rejected / modified
)

# ── 工具函数 ──

def record_api_call(method: str, endpoint: str, status_code: int, duration: float):
    """记录一次 API 调用"""
    api_requests_total.labels(method=method, endpoint=endpoint, status_code=str(status_code)).inc()
    api_request_duration_seconds.labels(method=method, endpoint=endpoint).observe(duration)


def record_ai_inference(
    scenario: str,
    model: str,
    duration: float,
    input_tokens: int,
    output_tokens: int,
    confidence: float,
    status: str = "success",
):
    """记录一次 AI 推理"""
    ai_inference_total.labels(scenario=scenario, model=model, status=status).inc()
    ai_inference_duration_seconds.labels(scenario=scenario, model=model).observe(duration)
    ai_token_consumed_total.labels(scenario=scenario, model=model, token_type="input").inc(input_tokens)
    ai_token_consumed_total.labels(scenario=scenario, model=model, token_type="output").inc(output_tokens)
    ai_confidence_score.labels(scenario=scenario).observe(confidence)
