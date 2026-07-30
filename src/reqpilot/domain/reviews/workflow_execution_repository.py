"""WorkflowExecutionRepository Protocol — 创建、查询、ownership 转换与 checkpoint sync。"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID

from reqpilot.domain.reviews.workflow_execution import ReviewWorkflowExecution


class WorkflowExecutionRepository(Protocol):
    # ── create ──

    def enqueue(self, execution: ReviewWorkflowExecution) -> ReviewWorkflowExecution: ...

    # ── query by id ──

    def get_by_id(self, project_id: UUID, execution_id: UUID) -> ReviewWorkflowExecution | None: ...

    def get_by_request_id(
        self, project_id: UUID, request_id: UUID
    ) -> ReviewWorkflowExecution | None: ...

    def get_active_for_review_run(
        self, project_id: UUID, review_run_id: UUID
    ) -> ReviewWorkflowExecution | None: ...

    # ── scheduling selects ──

    def select_next_queued_for_update(self) -> ReviewWorkflowExecution | None: ...

    def select_stale_running_for_update(
        self, project_id: UUID, execution_id: UUID, stale_before: datetime
    ) -> ReviewWorkflowExecution | None: ...

    def list_stale_running(
        self, stale_before: datetime, limit: int
    ) -> list[ReviewWorkflowExecution]: ...

    def select_awaiting_human_for_update(
        self, project_id: UUID, execution_id: UUID
    ) -> ReviewWorkflowExecution | None: ...

    def select_next_stale_running_for_update(
        self, stale_before: datetime
    ) -> ReviewWorkflowExecution | None:
        """SELECT FOR UPDATE SKIP LOCKED next stale RUNNING execution。

        WHERE status='running' AND processing_started_at < stale_before。
        ORDER BY processing_started_at ASC, id ASC。
        不自行 commit。
        """
        ...

    # ── execution ownership ──

    def claim_queued(
        self,
        project_id: UUID,
        execution_id: UUID,
        processing_token: UUID,
        worker_id: str,
        started_at: datetime,
    ) -> ReviewWorkflowExecution:
        """CAS: QUEUED → RUNNING，checkpoint_generation +1。

        WHERE status='queued'。SET status='running', processing lease, started_at。
        checkpoint_generation 递增 1。
        Fail: IllegalStateTransitionError。
        """
        ...

    def takeover_stale_running(
        self,
        project_id: UUID,
        execution_id: UUID,
        processing_token: UUID,
        worker_id: str,
        started_at: datetime,
        stale_before: datetime,
    ) -> ReviewWorkflowExecution:
        """CAS: stale RUNNING → RUNNING，checkpoint_generation +1。

        WHERE status='running' AND processing_started_at < stale_before。
        SET 新 processing lease，checkpoint_generation +1，清除旧错误。
        Fail: NotFoundError（不在 RUNNING）/ IllegalStateTransitionError（不 stale）。
        """
        ...

    def renew_running(
        self,
        project_id: UUID,
        execution_id: UUID,
        processing_token: UUID,
    ) -> ReviewWorkflowExecution:
        """刷新 RUNNING lease 的 processing_started_at。

        WHERE status='running' AND processing_token=match。
        SET processing_started_at=now。
        Fail: StaleProcessingConflictError | IllegalStateTransitionError。
        """
        ...

    def mark_awaiting_human(
        self,
        project_id: UUID,
        execution_id: UUID,
        processing_token: UUID,
        awaiting_human_at: datetime,
    ) -> ReviewWorkflowExecution:
        """RUNNING → AWAITING_HUMAN，checkpoint_generation 不变。

        WHERE status='running' AND processing_token=match。
        SET status='awaiting_human', awaiting_human_at, 清除 processing lease。
        """
        ...

    def fail_running(
        self,
        project_id: UUID,
        execution_id: UUID,
        processing_token: UUID,
        error_code: str,
        error_message: str,
    ) -> ReviewWorkflowExecution:
        """RUNNING → FAILED，checkpoint_generation 不变。

        WHERE status='running' AND processing_token=match。
        SET status='failed', last_error_code, last_error_message, 清除 processing lease。
        """
        ...

    def mark_cancelled(
        self,
        project_id: UUID,
        execution_id: UUID,
    ) -> ReviewWorkflowExecution:
        """将执行标记为已取消。"""
        ...

    def complete_running(
        self,
        project_id: UUID,
        execution_id: UUID,
        processing_token: UUID,
        completed_at: datetime,
    ) -> ReviewWorkflowExecution:
        """RUNNING → COMPLETED，checkpoint_generation 不变。

        WHERE status='running' AND processing_token=match。
        SET status='completed', completed_at，清除 processing lease。
        """
        ...

    # ── adopt / reconciliation ──

    def adopt_queued_awaiting_human(
        self,
        project_id: UUID,
        execution_id: UUID,
        awaiting_human_at: datetime,
    ) -> ReviewWorkflowExecution:
        """adopt QUEUED → AWAITING_HUMAN，checkpoint_generation +1。

        用于恢复已由其他路径完成的 graph interrupt 场景。
        不设置 worker_id（非 RUNNING 状态）。
        """
        ...

    def adopt_queued_completed(
        self,
        project_id: UUID,
        execution_id: UUID,
        completed_at: datetime,
    ) -> ReviewWorkflowExecution:
        """adopt QUEUED → COMPLETED，checkpoint_generation +1。

        用于恢复已由其他路径完成的 workflow 场景。
        不设置 worker_id（非 RUNNING 状态）。
        """
        ...

    def recover_awaiting_human(
        self,
        project_id: UUID,
        execution_id: UUID,
    ) -> ReviewWorkflowExecution:
        """recover AWAITING_HUMAN 供 recovery service 使用，checkpoint_generation +1。

        WHERE status='awaiting_human'。不设置 worker_id。
        SET worker_id, updated_at。不设 processing lease。
        """
        ...

    def recover_stale_running_completed(
        self,
        project_id: UUID,
        execution_id: UUID,
        stale_before: datetime,
    ) -> ReviewWorkflowExecution:
        """stale RUNNING → COMPLETED，checkpoint_generation +1。

        WHERE status='running' AND processing_started_at < stale_before。
        SET status='completed', completed_at，清除 lease 和错误。
        """
        ...

    def reconcile_failed_from_stale_running(
        self,
        project_id: UUID,
        execution_id: UUID,
        error_code: str,
        error_message: str,
        stale_before: datetime,
    ) -> ReviewWorkflowExecution:
        """stale RUNNING → FAILED，checkpoint_generation +1。

        WHERE status='running' AND processing_started_at < stale_before。
        SET status='failed', error fields, 清除 lease。
        """
        ...

    def reconcile_awaiting_human_completed(
        self,
        project_id: UUID,
        execution_id: UUID,
        decision_id: UUID,
        completed_at: datetime,
    ) -> ReviewWorkflowExecution:
        """AWAITING_HUMAN → COMPLETED，checkpoint_generation +1。

        WHERE status='awaiting_human'。
        SET status='completed', completed_at, checkpoint_synchronized=false,
        清除 sync lease。
        """
        ...

    # ── checkpoint sync ownership ──

    def claim_checkpoint_sync_idle(
        self,
        project_id: UUID,
        execution_id: UUID,
        sync_token: UUID,
        sync_worker_id: str,
    ) -> ReviewWorkflowExecution:
        """CAS 获取 idle checkpoint sync lease。

        WHERE status IN ('awaiting_human','completed')
            AND checkpoint_synchronized=false AND checkpoint_sync_token IS NULL。
        SET sync_token, sync_started_at, sync_worker_id。
        checkpoint_generation 不变。
        """
        ...

    def takeover_stale_checkpoint_sync(
        self,
        project_id: UUID,
        execution_id: UUID,
        sync_token: UUID,
        sync_worker_id: str,
        stale_before: datetime,
    ) -> ReviewWorkflowExecution:
        """takeover stale checkpoint sync lease，checkpoint_generation +1。

        WHERE status IN ('awaiting_human','completed')
            AND checkpoint_synchronized=false
            AND checkpoint_sync_token IS NOT NULL
            AND checkpoint_sync_started_at < stale_before。
        SET 新 sync_token, sync_started_at, sync_worker_id，
        checkpoint_generation +1，清除 sync_error_code。
        """
        ...

    def mark_checkpoint_synchronized(
        self,
        project_id: UUID,
        execution_id: UUID,
        sync_token: UUID,
        synced_at: datetime,
        expected_generation: int,
        expected_sync_worker_id: str,
        expected_status: str,
    ) -> ReviewWorkflowExecution:
        """CAS 标记 checkpoint 同步完成。

        四字段 CAS：checkpoint_generation + checkpoint_sync_token
            + checkpoint_sync_worker_id + status 全部匹配。
        SET checkpoint_synchronized=true, checkpoint_synced_at,
        清除 sync lease 和 sync_error_code。
        Fail: StaleGenerationConflictError（任一 CAS 不匹配）。
        """
        ...

    def mark_checkpoint_sync_pending(
        self,
        project_id: UUID,
        execution_id: UUID,
        sync_token: UUID,
        expected_generation: int,
        expected_sync_worker_id: str,
        expected_status: str,
        safe_error_code: str,
    ) -> ReviewWorkflowExecution:
        """CAS 标记 checkpoint sync 待重试。

        四字段 CAS：checkpoint_generation + checkpoint_sync_token
            + checkpoint_sync_worker_id + status 全部匹配。
        SET checkpoint_synchronized=false, checkpoint_synced_at=null,
            checkpoint_sync_error_code=safe_error_code,
            清除 checkpoint_sync_token/started_at/worker_id。
        Fail: StaleGenerationConflictError。
        """
        ...

    # ── checkpoint sync pending query ──

    def list_checkpoint_sync_pending(self, limit: int) -> list[ReviewWorkflowExecution]: ...

    def select_next_checkpoint_sync_pending(
        self,
        stale_before: datetime,
    ) -> ReviewWorkflowExecution | None:
        """SELECT FOR UPDATE SKIP LOCKED next pending checkpoint sync。

        选择 idle（checkpoint_sync_token IS NULL）或
        stale claimed（checkpoint_sync_token IS NOT NULL AND
        checkpoint_sync_started_at < stale_before）。
        WHERE status IN ('awaiting_human','completed')
            AND checkpoint_synchronized=false。
        ORDER BY updated_at ASC, id ASC。
        """
        ...

    # ── attempt management ──

    def get_next_attempt_number(self, project_id: UUID, review_run_id: UUID) -> int:
        """返回同 ReviewRun 下最大 attempt_number + 1，若无历史执行则返回 1。"""
        ...

    # ── human review finalization ──

    def complete_awaiting_human(
        self,
        project_id: UUID,
        execution_id: UUID,
        decision_id: UUID,
        completed_at: datetime,
    ) -> ReviewWorkflowExecution:
        """AWAITING_HUMAN → COMPLETED，checkpoint_generation +1。

        SELECT FOR UPDATE。SET status='completed', completed_at,
        checkpoint_generation +1, checkpoint_synchronized=false, 清除 sync lease。
        """
        ...
