"""RetryReviewExecutionService——对 FAILED execution 创建新的 WorkflowExecution。

在同一事务内 CAS 锁定 ReviewRun，确保并发安全。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.enums import ReviewRunStatus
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
        uow = self._uow_factory()
        with uow:
            # 1) 加载并验证旧 execution
            old_exec = uow.workflow_executions.get_by_id(
                input.project_id, input.failed_execution_id
            )
            if old_exec is None:
                raise NotFoundError("Workflow execution not found")
            if old_exec.review_run_id != input.review_run_id:
                raise NotFoundError("Execution does not belong to review run")
            if old_exec.status is not WorkflowExecutionStatus.FAILED:
                raise ConflictError(
                    f"Only FAILED executions retry, current: {old_exec.status.value}"
                )

            # 2) CAS: SELECT FOR UPDATE ReviewRun，验证仍然是 FAILED
            review_run = uow.review_runs.get_by_id(input.project_id, input.review_run_id)
            if review_run is None:
                raise NotFoundError("ReviewRun not found")
            if review_run.status is not ReviewRunStatus.FAILED:
                raise ConflictError(f"ReviewRun must be FAILED, current: {review_run.status.value}")

            # 3) 幂等：相同 request_id 是否已有新 execution
            existing = uow.workflow_executions.get_by_request_id(input.project_id, input.request_id)
            if existing is not None:
                uow.commit()
                return RetryExecutionResult(
                    workflow_execution_id=existing.id,
                    status=existing.status.value,
                    idempotent=True,
                    attempt_number=existing.attempt_number,
                )

            # 4) 在锁定事务内：reset ReviewRun + 计算 attempt_number
            uow.review_runs.reset_to_pending(input.project_id, input.review_run_id)
            next_attempt = uow.workflow_executions.get_next_attempt_number(
                input.project_id, input.review_run_id
            )

            # 5) 创建新 execution
            new_exec = ReviewWorkflowExecution(
                project_id=input.project_id,
                review_run_id=input.review_run_id,
                request_id=input.request_id,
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
