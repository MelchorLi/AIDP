"""
模块2: Agent 编排单元测试
"""

import pytest

from module_02_ai_agent.src.agent.hitl import HITLDecision, HITLManager
from module_02_ai_agent.src.agent.orchestrator import AgentConfig, AgentOrchestrator
from module_02_ai_agent.src.agent.tools.data_tools import (
    TOOL_DEFINITIONS,
    DataTools,
    ToolResult,
)
from module_02_ai_agent.src.agent.tools.kg_tools import KG_TOOL_DEFINITIONS, KGTools


class TestAgentConfig:
    """Agent 配置"""

    def test_default_config(self):
        config = AgentConfig(scenario="competitor_monitor")
        assert config.scenario == "competitor_monitor"
        assert config.model == "gpt-4o"
        assert config.max_iterations == 5
        assert config.confidence_threshold == 0.7

    def test_custom_config(self):
        config = AgentConfig(
            scenario="health_diagnosis",
            model="gpt-4o-mini",
            temperature=0.3,
            enable_rag=False,
            enable_hitl=False,
        )
        assert config.enable_rag is False
        assert config.enable_hitl is False


class TestToolDefinitions:
    """工具定义"""

    def test_all_tools_have_required_fields(self):
        for tool in TOOL_DEFINITIONS + KG_TOOL_DEFINITIONS:
            assert "name" in tool
            assert "description" in tool
            assert "parameters" in tool

    def test_data_tools_count(self):
        assert len(TOOL_DEFINITIONS) == 5  # 5 个数据工具

    def test_kg_tools_count(self):
        assert len(KG_TOOL_DEFINITIONS) == 3  # 3 个 KG 工具


class TestToolResult:
    """工具结果"""

    def test_success_result(self):
        result = ToolResult(success=True, data={"price": 10.5})
        assert result.success is True
        assert result.data["price"] == 10.5

    def test_error_result(self):
        result = ToolResult(success=False, error="连接超时")
        assert result.success is False
        assert "超时" in result.error


class TestHITLManager:
    """HITL 审核管理"""

    async def test_submit_high_confidence(self):
        """高置信度自动通过"""
        manager = HITLManager()
        result = await manager.submit_for_review(
            scenario="competitor_monitor",
            input_data={},
            output_data={"alert_level": "中"},
            confidence=0.92,
        )
        assert "_hitl_pending" not in result  # 自动通过，不加审核标记

    async def test_submit_low_confidence(self):
        """低置信度提交审核"""
        manager = HITLManager()
        result = await manager.submit_for_review(
            scenario="health_diagnosis",
            input_data={"store_id": "S001"},
            output_data={"health_score": 65.0},
            confidence=0.60,
        )
        assert result.get("_hitl_pending") is True
        assert "_hitl_decision_id" in result

    async def test_pending_queue(self):
        manager = HITLManager()
        # 提交几个低置信度决策
        for i in range(3):
            await manager.submit_for_review(
                scenario="competitor_monitor",
                input_data={},
                output_data={},
                confidence=0.5 + i * 0.1,
            )
        pending = await manager.get_pending_queue()
        assert len(pending) == 3

    async def test_resolve_decision(self):
        manager = HITLManager()
        result = await manager.submit_for_review(
            scenario="health_diagnosis",
            input_data={},
            output_data={},
            confidence=0.55,
        )
        decision_id = result["_hitl_decision_id"]

        resolved = await manager.resolve_decision(
            decision_id=decision_id,
            action="modified",
            reviewer="analyst_001",
            comment="已修正健康度评分",
            modified_output={"health_score": 72.0},
        )
        assert resolved.status == "modified"
        assert resolved.reviewer == "analyst_001"

    async def test_queue_stats(self):
        manager = HITLManager()
        stats = await manager.get_queue_stats()
        assert stats.pending_count >= 0
        assert isinstance(stats.avg_confidence_pending, float)


class TestHITLDecision:
    """HITL 决策模型"""

    def test_default_values(self):
        decision = HITLDecision(scenario="competitor_monitor")
        assert decision.status == "pending"
        assert decision.decision_id != ""
        assert decision.ttl_hours == 24
