"""ApplyHumanReviewDecisionService unit tests — 模拟 Repository。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from reqpilot.application.review.apply_human_review_decision import (
    ApplyHumanReviewDecisionInput,
    ApplyHumanReviewDecisionResult,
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


class TestNotFound:
    def test_execution_not_found(self) -> None:
        inp = _make_input()

        class FakeUow:
            class workflow_executions:
                @staticmethod
                def select_awaiting_human_for_update(*a, **kw):
                    return None

            class review_decisions:
                @staticmethod
                def get_by_submission(*a, **kw):
                    return None

                @staticmethod
                def get_for_review_run(*a, **kw):
                    return None

            def __enter__(self):
                return self

            def __exit__(self, *a):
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
            status = None

        class FakeUow:
            class workflow_executions:
                @staticmethod
                def select_awaiting_human_for_update(*a, **kw):
                    return FakeExec()

            class review_decisions:
                @staticmethod
                def get_by_submission(*a, **kw):
                    return None

                @staticmethod
                def get_for_review_run(*a, **kw):
                    return None

            def __enter__(self):
                return self

            def __exit__(self, *a):
                pass

        svc = ApplyHumanReviewDecisionService(lambda: FakeUow())
        with pytest.raises(ValidationError, match="不一致"):
            svc(inp)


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
                def select_awaiting_human_for_update(*a, **kw):
                    return FakeExec()

            class review_decisions:
                @staticmethod
                def get_by_submission(*a, **kw):
                    return existing

            def __enter__(self):
                return self

            def __exit__(self, *a):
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
                def select_awaiting_human_for_update(*a, **kw):
                    return FakeExec()

            class review_decisions:
                @staticmethod
                def get_by_submission(*a, **kw):
                    return existing

            def __enter__(self):
                return self

            def __exit__(self, *a):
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
            submission_id=uuid4(),  # 不同的 submission
            decision=HumanReviewDecision.APPROVE,
            decided_at=datetime.now(UTC),
        )

        class FakeExec:
            review_run_id = inp.review_run_id

        class FakeUow:
            class workflow_executions:
                @staticmethod
                def select_awaiting_human_for_update(*a, **kw):
                    return FakeExec()

            class review_decisions:
                @staticmethod
                def get_by_submission(*a, **kw):
                    return None

                @staticmethod
                def get_for_review_run(*a, **kw):
                    return existing

            def __enter__(self):
                return self

            def __exit__(self, *a):
                pass

        svc = ApplyHumanReviewDecisionService(lambda: FakeUow())
        with pytest.raises(ConflictError, match="已有 Decision"):
            svc(inp)
