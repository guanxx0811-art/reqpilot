"""ApplyHumanReviewDecisionService unit tests —— 模拟 Repository。"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
import sqlalchemy.exc as sa_exc

from reqpilot.application.review.apply_human_review_decision import (
    ApplyHumanReviewDecisionInput,
    ApplyHumanReviewDecisionService,
)
from reqpilot.domain.errors import ConflictError, NotFoundError, ValidationError
from reqpilot.domain.reviews.review_decision import (
    HumanReviewDecision,
    ReviewDecision,
)


def _make_input(**overrides: object) -> ApplyHumanReviewDecisionInput:
    defaults: dict[str, object] = {
        "project_id": uuid4(),
        "review_run_id": uuid4(),
        "workflow_execution_id": uuid4(),
        "submission_id": uuid4(),
        "decision": HumanReviewDecision.APPROVE,
    }
    defaults.update(overrides)
    return ApplyHumanReviewDecisionInput(**defaults)  # type: ignore[arg-type]


# ── helpers for constructing IntegrityError with known constraint_name ──


class _FakeDiag:
    def __init__(self, constraint_name: str) -> None:
        self.constraint_name = constraint_name


class _FakeOrig:
    def __init__(self, constraint_name: str) -> None:
        self.diag = _FakeDiag(constraint_name)


def _make_integrity_error(constraint_name: str) -> sa_exc.IntegrityError:
    """Construct a real SQLAlchemy IntegrityError with a specific constraint_name."""
    orig = _FakeOrig(constraint_name)
    return sa_exc.IntegrityError("TEST STATEMENT", {"param": "x"}, orig)


# ── input validation ───────────────────────────────────────────────────────


class TestInputValidation:
    def test_non_uuid_project_id_rejected(self) -> None:
        inp = _make_input(project_id="not-a-uuid")
        svc = ApplyHumanReviewDecisionService(lambda: None)  # type: ignore[arg-type]
        with pytest.raises(ValidationError, match="project_id"):
            svc(inp)

    def test_non_enum_decision_rejected(self) -> None:
        inp = _make_input(decision="approve")
        svc = ApplyHumanReviewDecisionService(lambda: None)  # type: ignore[arg-type]
        with pytest.raises(ValidationError, match="decision"):
            svc(inp)


# ── not found / mismatch ───────────────────────────────────────────────────


class TestNotFound:
    def test_execution_not_found(self) -> None:
        inp = _make_input()

        class FakeUow:
            class workflow_executions:
                @staticmethod
                def select_awaiting_human_for_update(*a: Any, **kw: Any) -> None:
                    return None

            class review_decisions:
                @staticmethod
                def get_by_submission(*a: Any, **kw: Any) -> None:
                    return None

                @staticmethod
                def get_for_review_run(*a: Any, **kw: Any) -> None:
                    return None

            def __enter__(self) -> FakeUow:
                return self

            def __exit__(self, *a: Any) -> None:
                pass

        svc = ApplyHumanReviewDecisionService(lambda: FakeUow())
        with pytest.raises(NotFoundError, match="WorkflowExecution"):
            svc(inp)


class TestExecutionMismatch:
    def test_review_run_id_mismatch(self) -> None:
        inp = _make_input()
        real_rid = uuid4()

        class FakeExec:
            review_run_id = real_rid

        class FakeUow:
            class workflow_executions:
                @staticmethod
                def select_awaiting_human_for_update(*a: Any, **kw: Any) -> FakeExec:
                    return FakeExec()

            class review_decisions:
                @staticmethod
                def get_by_submission(*a: Any, **kw: Any) -> None:
                    return None

                @staticmethod
                def get_for_review_run(*a: Any, **kw: Any) -> None:
                    return None

            def __enter__(self) -> FakeUow:
                return self

            def __exit__(self, *a: Any) -> None:
                pass

        svc = ApplyHumanReviewDecisionService(lambda: FakeUow())
        with pytest.raises(ValidationError, match="不一致"):
            svc(inp)


# ── idempotent ─────────────────────────────────────────────────────────────


class TestIdempotent:
    def test_same_submission_same_payload_returns_idempotent(self) -> None:
        inp = _make_input()
        existing = ReviewDecision(
            project_id=inp.project_id,
            review_run_id=inp.review_run_id,
            workflow_execution_id=inp.workflow_execution_id,
            submission_id=inp.submission_id,
            decision=HumanReviewDecision.APPROVE,
            decided_at=datetime.now(UTC),
        )

        class FakeExec:
            review_run_id = inp.review_run_id

        class FakeUow:
            class workflow_executions:
                @staticmethod
                def select_awaiting_human_for_update(*a: Any, **kw: Any) -> FakeExec:
                    return FakeExec()

            class review_decisions:
                @staticmethod
                def get_by_submission(*a: Any, **kw: Any) -> ReviewDecision:
                    return existing

            def __enter__(self) -> FakeUow:
                return self

            def __exit__(self, *a: Any) -> None:
                pass

        svc = ApplyHumanReviewDecisionService(lambda: FakeUow())
        result = svc(inp)
        assert result.idempotent is True
        assert result.decision_id == existing.id

    def test_same_submission_different_payload_conflict(self) -> None:
        inp = _make_input(decision=HumanReviewDecision.APPROVE)
        existing = ReviewDecision(
            project_id=inp.project_id,
            review_run_id=inp.review_run_id,
            workflow_execution_id=inp.workflow_execution_id,
            submission_id=inp.submission_id,
            decision=HumanReviewDecision.REJECT,
            decided_at=datetime.now(UTC),
        )

        class FakeExec:
            review_run_id = inp.review_run_id

        class FakeUow:
            class workflow_executions:
                @staticmethod
                def select_awaiting_human_for_update(*a: Any, **kw: Any) -> FakeExec:
                    return FakeExec()

            class review_decisions:
                @staticmethod
                def get_by_submission(*a: Any, **kw: Any) -> ReviewDecision:
                    return existing

            def __enter__(self) -> FakeUow:
                return self

            def __exit__(self, *a: Any) -> None:
                pass

        svc = ApplyHumanReviewDecisionService(lambda: FakeUow())
        with pytest.raises(ConflictError, match="已有不同 payload"):
            svc(inp)


class TestExistingDecisionConflict:
    def test_different_submission_after_decision_conflict(self) -> None:
        inp = _make_input()
        existing = ReviewDecision(
            project_id=inp.project_id,
            review_run_id=inp.review_run_id,
            workflow_execution_id=inp.workflow_execution_id,
            submission_id=uuid4(),
            decision=HumanReviewDecision.APPROVE,
            decided_at=datetime.now(UTC),
        )

        class FakeExec:
            review_run_id = inp.review_run_id

        class FakeUow:
            class workflow_executions:
                @staticmethod
                def select_awaiting_human_for_update(*a: Any, **kw: Any) -> FakeExec:
                    return FakeExec()

            class review_decisions:
                @staticmethod
                def get_by_submission(*a: Any, **kw: Any) -> None:
                    return None

                @staticmethod
                def get_for_review_run(*a: Any, **kw: Any) -> ReviewDecision:
                    return existing

            def __enter__(self) -> FakeUow:
                return self

            def __exit__(self, *a: Any) -> None:
                pass

        svc = ApplyHumanReviewDecisionService(lambda: FakeUow())
        with pytest.raises(ConflictError, match="已有 Decision"):
            svc(inp)


# ── known IntegrityError constraint mapping ────────────────────────────────


class TestKnownConstraintMapping:
    """验证 service 对已知约束的正确映射——submission_unique / one_per_run。"""

    def test_submission_unique_idempotent(self) -> None:
        """_apply 抛 submission_unique → fresh UoW 查到同 submission → 幂等。"""
        inp = _make_input()
        existing = ReviewDecision(
            project_id=inp.project_id,
            review_run_id=inp.review_run_id,
            workflow_execution_id=inp.workflow_execution_id,
            submission_id=inp.submission_id,
            decision=HumanReviewDecision.APPROVE,
            decided_at=datetime.now(UTC),
        )
        integrity_exc = _make_integrity_error("review_decision_submission_unique")

        call_count = 0

        class FakeUow:
            class workflow_executions:
                @staticmethod
                def select_awaiting_human_for_update(*a: Any, **kw: Any) -> None:
                    return None

            class review_decisions:
                @staticmethod
                def get_by_submission(*a: Any, **kw: Any) -> ReviewDecision | None:
                    nonlocal call_count
                    call_count += 1
                    if call_count == 1:
                        raise integrity_exc
                    return existing

                @staticmethod
                def get_for_review_run(*a: Any, **kw: Any) -> ReviewDecision | None:
                    return None

            def __enter__(self) -> FakeUow:
                return self

            def __exit__(self, *a: Any) -> None:
                pass

        svc = ApplyHumanReviewDecisionService(lambda: FakeUow())
        result = svc(inp)
        assert result.idempotent is True
        assert result.decision_id == existing.id

    def test_one_per_run_idempotent(self) -> None:
        """_apply 抛 one_per_run → fresh UoW 查到现有 Decision → 幂等。"""
        inp = _make_input()
        existing = ReviewDecision(
            project_id=inp.project_id,
            review_run_id=inp.review_run_id,
            workflow_execution_id=inp.workflow_execution_id,
            submission_id=inp.submission_id,
            decision=HumanReviewDecision.APPROVE,
            decided_at=datetime.now(UTC),
        )
        integrity_exc = _make_integrity_error("review_decision_one_per_run")

        call_count = 0

        class FakeUow:
            class workflow_executions:
                @staticmethod
                def select_awaiting_human_for_update(*a: Any, **kw: Any) -> None:
                    return None

            class review_decisions:
                @staticmethod
                def get_by_submission(*a: Any, **kw: Any) -> ReviewDecision | None:
                    nonlocal call_count
                    call_count += 1
                    if call_count == 1:
                        raise integrity_exc
                    return None

                @staticmethod
                def get_for_review_run(*a: Any, **kw: Any) -> ReviewDecision | None:
                    return existing

            def __enter__(self) -> FakeUow:
                return self

            def __exit__(self, *a: Any) -> None:
                pass

        svc = ApplyHumanReviewDecisionService(lambda: FakeUow())
        result = svc(inp)
        assert result.idempotent is True
        assert result.decision_id == existing.id

    def test_one_per_run_different_payload_conflict(self) -> None:
        """one_per_run winner 的 payload 不匹配 → ConflictError。"""
        inp = _make_input(decision=HumanReviewDecision.APPROVE)
        existing = ReviewDecision(
            project_id=inp.project_id,
            review_run_id=inp.review_run_id,
            workflow_execution_id=inp.workflow_execution_id,
            submission_id=uuid4(),  # 不同 submission
            decision=HumanReviewDecision.REJECT,  # 不同 decision
            decided_at=datetime.now(UTC),
        )
        integrity_exc = _make_integrity_error("review_decision_one_per_run")

        call_count = 0

        class FakeUow:
            class workflow_executions:
                @staticmethod
                def select_awaiting_human_for_update(*a: Any, **kw: Any) -> None:
                    return None

            class review_decisions:
                @staticmethod
                def get_by_submission(*a: Any, **kw: Any) -> ReviewDecision | None:
                    nonlocal call_count
                    call_count += 1
                    if call_count == 1:
                        raise integrity_exc
                    return None

                @staticmethod
                def get_for_review_run(*a: Any, **kw: Any) -> ReviewDecision | None:
                    return existing

            def __enter__(self) -> FakeUow:
                return self

            def __exit__(self, *a: Any) -> None:
                pass

        svc = ApplyHumanReviewDecisionService(lambda: FakeUow())
        with pytest.raises(ConflictError):
            svc(inp)


# ── unknown IntegrityError 原对象传播 ──────────────────────────────────────


class TestUnknownIntegrityError:
    def test_unknown_constraint_propagates_original_exception(self) -> None:
        """未知约束名的 IntegrityError 必须原样传播，不能转换或吞掉。"""
        inp = _make_input()
        original_exc = _make_integrity_error("unknown_review_constraint")

        class FakeUow:
            class workflow_executions:
                @staticmethod
                def select_awaiting_human_for_update(*a: Any, **kw: Any) -> None:
                    return None

            class review_decisions:
                @staticmethod
                def get_by_submission(*a: Any, **kw: Any) -> None:
                    raise original_exc

            def __enter__(self) -> FakeUow:
                return self

            def __exit__(self, *a: Any) -> None:
                pass

        svc = ApplyHumanReviewDecisionService(lambda: FakeUow())
        with pytest.raises(sa_exc.IntegrityError) as exc_info:
            svc(inp)

        assert exc_info.value is original_exc, "抛出的异常必须是原对象，不能是被转换的新对象"

    def test_unknown_constraint_not_mapped_to_conflict(self) -> None:
        """未知约束不得被映射为 ConflictError。"""
        inp = _make_input()
        original_exc = _make_integrity_error("some_random_constraint")

        class FakeUow:
            class workflow_executions:
                @staticmethod
                def select_awaiting_human_for_update(*a: Any, **kw: Any) -> None:
                    return None

            class review_decisions:
                @staticmethod
                def get_by_submission(*a: Any, **kw: Any) -> None:
                    raise original_exc

            def __enter__(self) -> FakeUow:
                return self

            def __exit__(self, *a: Any) -> None:
                pass

        svc = ApplyHumanReviewDecisionService(lambda: FakeUow())
        with pytest.raises(sa_exc.IntegrityError) as exc_info:
            svc(inp)

        # 确保不是 ConflictError
        assert not isinstance(exc_info.value, ConflictError)
        assert exc_info.value is original_exc
