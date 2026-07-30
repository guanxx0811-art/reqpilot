"""ReviewRun Repository Protocol。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from reqpilot.domain.reviews.entity import ReviewRun, ReviewRunSource


class ReviewRunRepository(Protocol):
    """ReviewRun 持久化端口。所有读取均强制 project_id 过滤。"""

    def create(self, run: ReviewRun, sources: Sequence[ReviewRunSource]) -> ReviewRun: ...

    def get_by_id(self, project_id: UUID, review_run_id: UUID) -> ReviewRun | None: ...

    def list_by_project(
        self, project_id: UUID, limit: int = 50, offset: int = 0
    ) -> list[ReviewRun]: ...

    def list_sources(self, project_id: UUID, review_run_id: UUID) -> list[ReviewRunSource]: ...

    def list_by_work_order(self, project_id: UUID, work_order_id: UUID) -> list[ReviewRun]: ...

    def mark_cancelled(
        self,
        project_id: UUID,
        review_run_id: UUID,
    ) -> ReviewRun: ...

    def claim_for_execution(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
        stale_before: datetime,
    ) -> ReviewRun:
        """Claim PENDING / FAILED / stale RUNNING → RUNNING，设置新 lease。"""
        ...

    def mark_awaiting_review(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
    ) -> ReviewRun:
        """RUNNING → AWAITING_REVIEW，验证 token 后清除 lease。"""
        ...

    def resume_after_human_review(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
    ) -> ReviewRun:
        """AWAITING_REVIEW → RUNNING，设置新 lease（不比对旧 token）。"""
        ...

    def complete(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
    ) -> ReviewRun:
        """RUNNING → COMPLETED，设置 completed_at 并清除 lease/错误。"""
        ...

    def fail_execution(
        self,
        project_id: UUID,
        review_run_id: UUID,
        token: UUID,
        error_code: str,
        error_message: str,
    ) -> ReviewRun:
        """RUNNING → FAILED，验证 worker token。"""
        ...

    def fail_awaiting_review(
        self,
        project_id: UUID,
        review_run_id: UUID,
        error_code: str,
        error_message: str,
    ) -> ReviewRun:
        """AWAITING_REVIEW → FAILED，不接收 worker token（lease 已释放）。"""
        ...

    def renew_execution_lease(
        self,
        project_id: UUID,
        review_run_id: UUID,
        processing_token: UUID,
    ) -> ReviewRun:
        """更新 processing_started_at，延长执行租约。

        仅 RUNNING + token 匹配时允许。
        stale token → StaleProcessingConflictError。
        非 RUNNING → IllegalStateTransitionError。
        不改变 status/error_code/error_message。
        """
        ...

    def takeover_stale_running(
        self,
        project_id: UUID,
        review_run_id: UUID,
        processing_token: UUID,
        stale_before: datetime,
    ) -> ReviewRun:
        """stale RUNNING takeover：校验旧 lease 已 stale，写入新 token。

        WHERE status='running' AND processing_started_at < stale_before。
        SET processing_token, processing_started_at=now。
        Fail: IllegalStateTransitionError（非 RUNNING 或不 stale）。
        """
        ...

    def fence_execution_lease(
        self,
        project_id: UUID,
        review_run_id: UUID,
        processing_token: UUID,
    ) -> ReviewRun:
        """事务内执行租约 fence——与 Requirement 持久化共享同一行锁。

        语义同 renew_execution_lease：SELECT FOR UPDATE → 校验 RUNNING → 校验 token
        → 刷新 processing_started_at。调用方负责在同一 UoW 内执行持久化。
        """
        ...

    def ensure_awaiting_review(
        self,
        project_id: UUID,
        review_run_id: UUID,
        processing_token: UUID,
    ) -> ReviewRun:
        """原子确保 AWAITING_REVIEW 状态（application 层幂等语义）。

        SELECT FOR UPDATE 内：
        - RUNNING + token 匹配 → 转为 AWAITING_REVIEW，清除 lease。
        - RUNNING + token 不匹配 → StaleProcessingConflictError。
        - 已是 AWAITING_REVIEW → 直接返回（目标已达成，不要求 token 仍有效）。
        - 其他状态 → IllegalStateTransitionError。
        """
        ...

    def reset_to_pending(
        self,
        project_id: UUID,
        review_run_id: UUID,
    ) -> ReviewRun:
        """FAILED → PENDING，清除 lease 和错误信息，允许重新入队。"""
        ...

    def reset_failed_to_pending_cas(
        self,
        project_id: UUID,
        review_run_id: UUID,
    ) -> bool:
        """CAS: UPDATE ... WHERE status='failed' RETURNING id。

        返回 True 表示成功获得 retry 所有权。
        返回 False 表示该行已不再是 FAILED（并发 winner 已修改）。
        """
        ...
