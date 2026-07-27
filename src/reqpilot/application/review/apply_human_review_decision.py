"""ApplyHumanReviewDecision —— 原子人工审核终结 Application Service。

单一 UoW 内完成：Decision 写入、ReviewRun 转 COMPLETED、
WorkflowExecution 转 COMPLETED（含 generation +1 与 sync lease 清除）。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.errors import ConflictError, NotFoundError, ValidationError
from reqpilot.domain.reviews.review_decision import (
    HumanReviewDecision,
    ReviewDecision,
)


def _constraint_name(exc: IntegrityError) -> str | None:
    diag = getattr(exc.orig, "diag", None)
    if diag is None:
        return None
    name = getattr(diag, "constraint_name", None)
    if isinstance(name, str):
        return name
    return None


def _validate_uuid(value: object, field: str) -> UUID:
    if not isinstance(value, UUID):
        raise ValidationError(f"{field} 必须为 UUID")
    return value


@dataclass(frozen=True, slots=True)
class ApplyHumanReviewDecisionInput:
    project_id: UUID
    review_run_id: UUID
    workflow_execution_id: UUID
    submission_id: UUID
    decision: HumanReviewDecision
    comment: str | None = None
    actor_id: str | None = None


@dataclass(frozen=True, slots=True)
class ApplyHumanReviewDecisionResult:
    decision_id: UUID
    project_id: UUID
    review_run_id: UUID
    workflow_execution_id: UUID
    submission_id: UUID
    decision: HumanReviewDecision
    idempotent: bool


_KNOWN_CONSTRAINTS = frozenset(
    {
        "review_decision_submission_unique",
        "review_decision_one_per_run",
    }
)


class ApplyHumanReviewDecisionService:
    """原子人工审核终结 Service。

    由 UoW 工厂驱动——每个调用创建独立事务。"""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def __call__(self, inp: ApplyHumanReviewDecisionInput) -> ApplyHumanReviewDecisionResult:
        # -- 1) 输入验证（事务外） --
        _validate_uuid(inp.project_id, "project_id")
        _validate_uuid(inp.review_run_id, "review_run_id")
        _validate_uuid(inp.workflow_execution_id, "workflow_execution_id")
        _validate_uuid(inp.submission_id, "submission_id")

        if not isinstance(inp.decision, HumanReviewDecision):
            raise ValidationError(
                f"decision 必须为 HumanReviewDecision，实际: {type(inp.decision).__name__}"
            )

        try:
            return self._apply(inp)
        except IntegrityError as exc:
            cname = _constraint_name(exc)
            if cname not in _KNOWN_CONSTRAINTS:
                raise
            return self._handle_concurrent(inp, cname)

    # ------------------------------------------------------------------ #
    # 主路径
    # ------------------------------------------------------------------ #

    def _apply(self, inp: ApplyHumanReviewDecisionInput) -> ApplyHumanReviewDecisionResult:
        uow = self._uow_factory()
        with uow:
            # 2) submission_id 幂等检查（必须在 execution 状态检查之前）
            existing = uow.review_decisions.get_by_submission(
                inp.project_id, inp.review_run_id, inp.submission_id
            )
            if existing is not None:
                return self._idempotent_check(inp, existing, uow)

            # 3) ReviewRun 是否已有 Decision
            existing_run = uow.review_decisions.get_for_review_run(
                inp.project_id, inp.review_run_id
            )
            if existing_run is not None:
                raise ConflictError(
                    f"ReviewRun {inp.review_run_id} 已有 Decision，"
                    f"不允许新 submission {inp.submission_id}"
                )

            # 4) SELECT FOR UPDATE 指定 WorkflowExecution
            execution = uow.workflow_executions.select_awaiting_human_for_update(
                inp.project_id, inp.workflow_execution_id
            )
            if execution is None:
                # 行锁 miss —— 可能已有并发 winner。收敛查询已有 Decision。
                return self._resolve_race(inp)

            # 5) 确认 execution.review_run_id 匹配
            if execution.review_run_id != inp.review_run_id:
                raise ValidationError(
                    f"Execution {inp.workflow_execution_id} "
                    f"的 review_run_id ({execution.review_run_id}) "
                    f"与输入 ({inp.review_run_id}) 不一致"
                )

            # 6) 创建 ReviewDecision（flush）
            decided_at = datetime.now(UTC)
            decision = ReviewDecision(
                project_id=inp.project_id,
                review_run_id=inp.review_run_id,
                workflow_execution_id=inp.workflow_execution_id,
                submission_id=inp.submission_id,
                decision=inp.decision,
                comment=inp.comment,
                actor_id=inp.actor_id,
                decided_at=decided_at,
                created_at=decided_at,
            )
            created = uow.review_decisions.create(decision)

            # 7) 生成事务内临时 token
            token = uuid4()

            # 8) ReviewRun: AWAITING_REVIEW → RUNNING → COMPLETED
            uow.review_runs.resume_after_human_review(inp.project_id, inp.review_run_id, token)
            uow.review_runs.complete(inp.project_id, inp.review_run_id, token)

            # 9) WorkflowExecution: AWAITING_HUMAN → COMPLETED
            uow.workflow_executions.complete_awaiting_human(
                inp.project_id,
                inp.workflow_execution_id,
                created.id,
                decided_at,
            )

            # 10) commit
            uow.commit()

        return ApplyHumanReviewDecisionResult(
            decision_id=created.id,
            project_id=inp.project_id,
            review_run_id=inp.review_run_id,
            workflow_execution_id=inp.workflow_execution_id,
            submission_id=inp.submission_id,
            decision=inp.decision,
            idempotent=False,
        )

    # ------------------------------------------------------------------ #
    # 竞态收敛
    # ------------------------------------------------------------------ #

    def _resolve_race(self, inp: ApplyHumanReviewDecisionInput) -> ApplyHumanReviewDecisionResult:
        """行锁 miss → 使用 fresh UoW 查询是否已有并发 winner。

        不再次修改 ReviewRun / Execution。
        """
        uow = self._uow_factory()
        with uow:
            # A. 相同 submission_id → 幂等检查
            existing = uow.review_decisions.get_by_submission(
                inp.project_id, inp.review_run_id, inp.submission_id
            )
            if existing is not None:
                return self._idempotent_check(inp, existing, uow)

            # B. 不同 submission，但 ReviewRun 已有 Decision → 冲突
            existing_run = uow.review_decisions.get_for_review_run(
                inp.project_id, inp.review_run_id
            )
            if existing_run is not None:
                raise ConflictError(
                    f"ReviewRun {inp.review_run_id} 已有 Decision，"
                    f"不允许新 submission {inp.submission_id}"
                )

        # C. 没有 Decision → 资源确实不存在
        raise NotFoundError(
            f"WorkflowExecution {inp.workflow_execution_id} 不存在或不在 AWAITING_HUMAN 状态"
        )

    # ------------------------------------------------------------------ #
    # 并发处理
    # ------------------------------------------------------------------ #

    def _handle_concurrent(
        self,
        inp: ApplyHumanReviewDecisionInput,
        constraint_name: str,
    ) -> ApplyHumanReviewDecisionResult:
        """约束冲突 → 回滚 → fresh UoW 查询胜者。"""
        uow = self._uow_factory()
        with uow:
            if constraint_name == "review_decision_submission_unique":
                winner = uow.review_decisions.get_by_submission(
                    inp.project_id, inp.review_run_id, inp.submission_id
                )
            else:
                winner = uow.review_decisions.get_for_review_run(inp.project_id, inp.review_run_id)

        if winner is None:
            raise ConflictError(f"并发 Decision 竞态：未能查询到 winner，约束={constraint_name}")

        return self._idempotent_check(inp, winner, None)

    # ------------------------------------------------------------------ #
    # 幂等判断
    # ------------------------------------------------------------------ #

    def _idempotent_check(
        self,
        inp: ApplyHumanReviewDecisionInput,
        existing: ReviewDecision,
        uow: UnitOfWork | None,
    ) -> ApplyHumanReviewDecisionResult:
        # 规范化 comment / actor_id
        norm_comment = (
            inp.comment.strip() if isinstance(inp.comment, str) and inp.comment.strip() else None
        )
        norm_actor = (
            inp.actor_id.strip() if isinstance(inp.actor_id, str) and inp.actor_id.strip() else None
        )

        # 验证 payload 匹配
        if (
            existing.project_id != inp.project_id
            or existing.review_run_id != inp.review_run_id
            or existing.workflow_execution_id != inp.workflow_execution_id
            or existing.submission_id != inp.submission_id
            or existing.decision is not inp.decision
            or existing.normalized_comment() != norm_comment
            or existing.normalized_actor_id() != norm_actor
        ):
            raise ConflictError(f"相同 submission_id {inp.submission_id} 已有不同 payload")

        return ApplyHumanReviewDecisionResult(
            decision_id=existing.id,
            project_id=existing.project_id,
            review_run_id=existing.review_run_id,
            workflow_execution_id=existing.workflow_execution_id,
            submission_id=existing.submission_id,
            decision=existing.decision,
            idempotent=True,
        )
