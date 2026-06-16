"""
Human-in-the-Loop 人工审核队列

当 Agent 置信度低于阈值时，将决策提交到审核队列。
审核者可以: approve / reject / modify
"""

import uuid
from datetime import datetime, timedelta
from typing import Any, Optional

from pydantic import BaseModel, Field

from common.logger import logger


class HITLDecision(BaseModel):
    """HITL 审核决策"""
    decision_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    scenario: str
    status: str = "pending"  # pending / approved / rejected / modified / expired
    input_data: dict = Field(default_factory=dict)
    output_data: dict = Field(default_factory=dict)
    confidence: float = 0.0
    reviewer: str = ""
    reviewer_comment: str = ""
    modified_output: Optional[dict] = None
    submitted_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    resolved_at: Optional[str] = None
    ttl_hours: int = 24  # 24 小时后自动过期


class HITLQueue(BaseModel):
    """审核队列摘要"""
    pending_count: int
    resolved_today: int
    avg_confidence_pending: float


class HITLManager:
    """
    HITL 审核管理器

    用法:
        hitl = HITLManager()
        result = await hitl.submit_for_review(
            scenario="competitor_monitor",
            input_data={...},
            output_data={...},
            confidence=0.65,
        )
    """

    def __init__(self):
        # 生产环境: 使用 Redis 或数据库存储队列
        self._queue: dict[str, HITLDecision] = {}

    async def submit_for_review(
        self,
        scenario: str,
        input_data: dict,
        output_data: dict,
        confidence: float,
    ) -> dict:
        """
        提交决策到审核队列

        Args:
            scenario: 场景名称
            input_data: 输入数据
            output_data: Agent 输出
            confidence: 置信度

        Returns:
            审核后的输出 (若自动通过则直接返回原输出)
        """
        # 高置信度自动通过
        if confidence >= 0.85:
            logger.info(f"置信度 {confidence:.2f} >= 0.85, 自动通过")
            return output_data

        decision = HITLDecision(
            scenario=scenario,
            input_data=input_data,
            output_data=output_data,
            confidence=confidence,
        )
        self._queue[decision.decision_id] = decision

        logger.warning(
            f"HITL 决策已提交审核: id={decision.decision_id}, "
            f"confidence={confidence:.2f}, scenario={scenario}"
        )

        # 返回带有审核标记的输出
        return {
            **output_data,
            "_hitl_pending": True,
            "_hitl_decision_id": decision.decision_id,
        }

    async def get_pending_queue(self) -> list[HITLDecision]:
        """获取待审核列表"""
        return [
            d for d in self._queue.values()
            if d.status == "pending"
            and not self._is_expired(d)
        ]

    async def resolve_decision(
        self,
        decision_id: str,
        action: str,  # approved / rejected / modified
        reviewer: str = "",
        comment: str = "",
        modified_output: Optional[dict] = None,
    ) -> HITLDecision:
        """
        处理审核决策

        Args:
            decision_id: 决策 ID
            action: approved / rejected / modified
            reviewer: 审核人
            comment: 审核意见
            modified_output: 修改后的输出 (action=modified 时需要)
        """
        if decision_id not in self._queue:
            raise ValueError(f"决策 {decision_id} 不存在")

        decision = self._queue[decision_id]
        decision.status = action
        decision.reviewer = reviewer
        decision.reviewer_comment = comment
        decision.resolved_at = datetime.now().isoformat()

        if action == "modified" and modified_output:
            decision.modified_output = modified_output

        logger.info(
            f"HITL 决策已审核: id={decision_id}, action={action}, reviewer={reviewer}"
        )
        return decision

    async def get_queue_stats(self) -> HITLQueue:
        """获取队列统计"""
        pending = await self.get_pending_queue()
        resolved = [
            d for d in self._queue.values()
            if d.status in ("approved", "rejected", "modified")
            and d.resolved_at
            and datetime.fromisoformat(d.resolved_at) > datetime.now() - timedelta(days=1)
        ]
        avg_conf = (
            sum(d.confidence for d in pending) / len(pending)
            if pending else 0.0
        )

        return HITLQueue(
            pending_count=len(pending),
            resolved_today=len(resolved),
            avg_confidence_pending=round(avg_conf, 3),
        )

    def _is_expired(self, decision: HITLDecision) -> bool:
        """检查决策是否过期"""
        submitted = datetime.fromisoformat(decision.submitted_at)
        return datetime.now() - submitted > timedelta(hours=decision.ttl_hours)

    async def expire_stale_decisions(self) -> int:
        """过期处理: 自动标记超时决策为 expired"""
        expired_count = 0
        for decision in self._queue.values():
            if decision.status == "pending" and self._is_expired(decision):
                decision.status = "expired"
                decision.resolved_at = datetime.now().isoformat()
                expired_count += 1

        if expired_count > 0:
            logger.info(f"过期处理: {expired_count} 条决策")

        return expired_count
