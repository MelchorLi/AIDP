"""
common.logger 单元测试
"""

import json

import pytest

from common.logger import get_trace_id, set_trace_id, setup_logger


class TestLogger:
    """统一日志模块测试"""

    def test_default_trace_id_empty(self):
        """验证未设置 trace_id 时返回空字符串"""
        t = get_trace_id()
        assert t == ""

    def test_set_and_get_trace_id(self):
        """验证 trace_id 设置和获取"""
        tid = set_trace_id()
        assert len(tid) == 16
        assert get_trace_id() == tid

    def test_set_custom_trace_id(self):
        """验证自定义 trace_id"""
        tid = set_trace_id("custom-trace-001")
        assert get_trace_id() == "custom-trace-001"

    def test_json_log_output(self, capsys):
        """验证日志输出为合法 JSON 格式"""
        logger = setup_logger("test_json", level="INFO", output="stdout")
        logger.info("测试日志消息")
        captured = capsys.readouterr()
        log_entry = json.loads(captured.out.strip())
        assert log_entry["level"] == "INFO"
        assert log_entry["message"] == "测试日志消息"
        assert log_entry["logger"] == "test_json"
        assert "timestamp" in log_entry
        assert "trace_id" in log_entry

    def test_log_with_exception(self, capsys):
        """验证异常日志包含 exception 字段"""
        logger = setup_logger("test_exc", level="ERROR", output="stdout")
        try:
            raise ValueError("测试异常")
        except ValueError:
            logger.exception("捕获异常")
        captured = capsys.readouterr()
        log_entry = json.loads(captured.out.strip())
        assert log_entry["level"] == "ERROR"
        assert "exception" in log_entry
        assert log_entry["exception"]["type"] == "ValueError"
        assert "测试异常" in log_entry["exception"]["message"]

    def test_different_log_levels(self, capsys):
        """验证不同日志级别"""
        logger = setup_logger("test_level", level="WARNING", output="stdout")
        logger.debug("debug 消息")
        logger.info("info 消息")
        logger.warning("warning 消息")
        captured = capsys.readouterr()
        assert "debug 消息" not in captured.out
        assert "info 消息" not in captured.out
        assert "warning 消息" in captured.out
