"""
统一日志模块

- JSON 格式输出，便于日志采集和检索
- trace_id 通过 contextvars 自动注入，支持异步上下文传播
- 生产环境禁止使用 print
"""

import json
import logging
import sys
import time
import uuid
from contextvars import ContextVar
from typing import Any

# contextvars 实现 trace_id 在异步调用链中自动传播
_trace_id_var: ContextVar[str] = ContextVar("trace_id", default="")


def set_trace_id(trace_id: str = "") -> str:
    """设置当前上下文的 trace_id，若未提供则自动生成"""
    if not trace_id:
        trace_id = uuid.uuid4().hex[:16]
    _trace_id_var.set(trace_id)
    return trace_id


def get_trace_id() -> str:
    """获取当前上下文的 trace_id"""
    return _trace_id_var.get()


class JSONFormatter(logging.Formatter):
    """JSON 格式日志格式化器"""

    def format(self, record: logging.LogRecord) -> str:
        log_entry: dict[str, Any] = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.", time.gmtime(record.created))
            + f"{int(record.msecs):03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "func": record.funcName,
            "line": record.lineno,
            "trace_id": get_trace_id(),
        }

        # 附加异常信息
        if record.exc_info and record.exc_info[1]:
            log_entry["exception"] = {
                "type": type(record.exc_info[1]).__name__,
                "message": str(record.exc_info[1]),
            }

        # 附加自定义字段
        for key in dir(record):
            if key.startswith("extra_"):
                log_entry[key[6:]] = getattr(record, key)

        return json.dumps(log_entry, ensure_ascii=False, default=str)


def setup_logger(
    name: str = "ai_data_platform",
    level: str = "INFO",
    output: str = "stdout",
) -> logging.Logger:
    """
    创建并配置 logger 实例

    Args:
        name: logger 名称
        level: 日志级别
        output: 输出目标，stdout / stderr / 文件路径
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False  # 禁止传播到 root logger，避免重复输出

    # 避免重复添加 handler
    if logger.handlers:
        return logger

    if output in ("stdout", "stderr"):
        handler = logging.StreamHandler(getattr(sys, output))
    else:
        handler = logging.FileHandler(output, encoding="utf-8")

    handler.setFormatter(JSONFormatter())
    logger.addHandler(handler)
    return logger


# 默认 logger 实例
logger = setup_logger()
