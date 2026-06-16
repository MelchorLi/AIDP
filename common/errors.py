"""
统一异常体系

所有平台异常继承自 PlatformError，便于上层统一捕获和处理。
"""


class PlatformError(Exception):
    """平台基础异常"""
    def __init__(self, message: str, *, code: str = "INTERNAL_ERROR", details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.details = details or {}


class ConfigError(PlatformError):
    """配置错误"""
    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="CONFIG_ERROR", **kwargs)


class DataQualityError(PlatformError):
    """数据质量异常 —— 数据校验不通过时抛出"""
    def __init__(self, message: str, *, table: str = "", check_name: str = "", **kwargs):
        super().__init__(message, code="DATA_QUALITY_ERROR", details={
            "table": table,
            "check_name": check_name,
            **(kwargs.get("details") or {}),
        }, **kwargs)


class DataIngestionError(PlatformError):
    """数据接入异常"""
    def __init__(self, message: str, *, source: str = "", **kwargs):
        super().__init__(message, code="DATA_INGESTION_ERROR", details={
            "source": source,
            **(kwargs.get("details") or {}),
        }, **kwargs)


class AgentInferenceError(PlatformError):
    """AI Agent 推理异常"""
    def __init__(self, message: str, *, agent_name: str = "", **kwargs):
        super().__init__(message, code="AGENT_INFERENCE_ERROR", details={
            "agent_name": agent_name,
            **(kwargs.get("details") or {}),
        }, **kwargs)


class AgentOutputValidationError(PlatformError):
    """AI Agent 输出校验异常 —— LLM 输出不符合预期 JSON Schema"""
    def __init__(self, message: str, *, raw_output: str = "", **kwargs):
        super().__init__(message, code="AGENT_OUTPUT_VALIDATION_ERROR", details={
            "raw_output": raw_output[:500],  # 截断，避免日志过大
            **(kwargs.get("details") or {}),
        }, **kwargs)


class GraphQueryError(PlatformError):
    """知识图谱查询异常"""
    def __init__(self, message: str, *, query_type: str = "", **kwargs):
        super().__init__(message, code="GRAPH_QUERY_ERROR", details={
            "query_type": query_type,
            **(kwargs.get("details") or {}),
        }, **kwargs)


class ExternalServiceError(PlatformError):
    """外部服务调用异常 —— 数据库、API、消息队列等外部依赖不可用时抛出"""
    def __init__(self, message: str, *, service: str = "", **kwargs):
        super().__init__(message, code="EXTERNAL_SERVICE_ERROR", details={
            "service": service,
            **(kwargs.get("details") or {}),
        }, **kwargs)
