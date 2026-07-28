"""RetryReviewExecutionService——对 FAILED execution 创建新的 WorkflowExecution。

使用 CAS（UPDATE WHERE status='failed' RETURNING id）保证并发安全。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.errors import ConflictError, NotFoundError
from reqpilot.domain.reviews.workflow_execution import (
    ReviewWorkflowExecution,
    WorkflowExecutionStatus,
)


@dataclass(frozen=True, slots=True)
class RetryExecutionInput:
    project_id: UUID
    review_run_id: UUID
    failed_execution_id: UUID
    request_id: UUID


@dataclass(frozen=True, slots=True)
class RetryExecutionResult:
    workflow_execution_id: UUID
    status: str
    idempotent: bool
    attempt_number: int


class RetryReviewExecutionService:
    """对 FAILED execution 创建新的 WorkflowExecution 重试。"""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def execute(self, input: RetryExecutionInput) -> RetryExecutionResult:
        pid = input.project_id
        rid = input.review_run_id
        wid = input.failed_execution_id
        req_id = input.request_id

        uow = self._uow_factory()
        with uow:
            # 1) 验证旧 execution 存在且属于同 ReviewRun
            old_exec = uow.workflow_executions.get_by_id(pid, wid)
            if old_exec is None:
                raise NotFoundError("Workflow execution not found")
            if old_exec.review_run_id != rid:
                raise NotFoundError("Execution does not belong to review run")
            if old_exec.status is not WorkflowExecutionStatus.FAILED:
                raise ConflictError(
                    f"Only FAILED executions retry, current: {old_exec.status.value}"
                )

            # 2) 幂等：在修改任何状态之前先查 request_id
            existing = uow.workflow_executions.get_by_request_id(pid, req_id)
            if existing is not None:
                if existing.project_id != pid or existing.review_run_id != rid:
                    raise ConflictError("request_id 属于不同的 project 或 review run")
                uow.commit()
                return RetryExecutionResult(
                    workflow_execution_id=existing.id,
                    status=existing.status.value,
                    idempotent=True,
                    attempt_number=existing.attempt_number,
                )

            # 3) CAS: 只有 UPDATE WHERE status='failed' RETURNING id 成功者获得所有权
            claimed = uow.review_runs.reset_failed_to_pending_cas(pid, rid)
            if not claimed:
                # CAS 失败 — ReviewRun 已不再是 FAILED
                # 再次检查是否已有同 request_id 的 execution（并发 winner）
                recheck = uow.workflow_executions.get_by_request_id(pid, req_id)
                if recheck is not None:
                    uow.commit()
                    return RetryExecutionResult(
                        workflow_execution_id=recheck.id,
                        status=recheck.status.value,
                        idempotent=True,
                        attempt_number=recheck.attempt_number,
                    )
                raise ConflictError("ReviewRun 已不再是 FAILED，retry 被拒绝")

            # 4) CAS 成功：计算 attempt_number + 创建新 execution
            next_attempt = uow.workflow_executions.get_next_attempt_number(pid, rid)
            new_exec = ReviewWorkflowExecution(
                project_id=pid,
                review_run_id=rid,
                request_id=req_id,
                attempt_number=next_attempt,
            )
            uow.workflow_executions.enqueue(new_exec)
            new_wid = new_exec.id
            uow.commit()

        return RetryExecutionResult(
            workflow_execution_id=new_wid,
            status="queued",
            idempotent=False,
            attempt_number=next_attempt,
        )
