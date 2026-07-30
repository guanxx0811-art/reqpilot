"""WorkOrderReviewDecision Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from reqpilot.domain.work_orders.review_decision import WorkOrderReviewDecision


class WorkOrderReviewDecisionRepository(Protocol):
    """人工审核决定持久化端口。"""

    def create(self, decision: WorkOrderReviewDecision) -> WorkOrderReviewDecision:
        """创建单条审核决定。submission_id 冲突时抛 ConflictError。"""
        ...

    def create_batch(
        self, decisions: Sequence[WorkOrderReviewDecision]
    ) -> list[WorkOrderReviewDecision]:
        """批量创建审核决定——原子写入。submission_id 冲突时抛 ConflictError。"""
        ...

    def list_by_work_order(
        self, project_id: UUID, work_order_id: UUID
    ) -> list[WorkOrderReviewDecision]:
        """列出工作单的所有审核决定。"""
        ...

    def list_by_review_run(
        self, project_id: UUID, review_run_id: UUID
    ) -> list[WorkOrderReviewDecision]:
        """列出某个 ReviewRun 的所有审核决定。"""
        ...

    def get_by_submission_id(
        self, project_id: UUID, work_order_id: UUID, submission_id: UUID
    ) -> list[WorkOrderReviewDecision]:
        """按 submission_id 查询已有决定——用于幂等检查。"""
        ...

    def get_by_requirement(
        self,
        project_id: UUID,
        work_order_id: UUID,
        review_run_id: UUID,
        requirement_id: UUID,
    ) -> WorkOrderReviewDecision | None:
        """获取某条 AI 候选的决定。"""
        ...
