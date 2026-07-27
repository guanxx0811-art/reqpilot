"""ExecuteReviewRunService 单元测试——使用 fake UoW 与 stub B3c/B3d。"""

from __future__ import annotations

from datetime import timedelta
from uuid import UUID, uuid4

import pytest

from reqpilot.application.review.execute_review_run_service import (
    ERROR_CODE_EXTRACTION_FAILED,
    ERROR_CODE_PERSISTENCE_FAILED,
    ExecuteReviewRunInput,
    ExecuteReviewRunResult,
    ExecuteReviewRunService,
    ReviewExecutionLease,
)
from reqpilot.application.review.extract_requirement_candidates_service import (
    ExtractionResult,
)
from reqpilot.application.review.persist_requirement_candidates_service import (
    PersistedCandidateBinding,
    PersistenceResult,
)
from reqpilot.domain.enums import ReviewRunStatus
from reqpilot.domain.errors import (
    IllegalStateTransitionError,
    ModelTransientError,
    NotFoundError,
    StaleProcessingConflictError,
)
from reqpilot.domain.evidence.entity import Evidence

_STALE = timedelta(minutes=5)


# ------------------------------------------------------------------ #
# Fake ReviewRun repository
# ------------------------------------------------------------------ #


class _FakeReviewRunRepo:
    """Fake ReviewRunRepository——跟踪 claim/fail/fence/renew/ensure 调用。"""

    def __init__(self, events: list[str]):
        self.events = events
        self._claim_error: Exception | None = None
        self._renew_error: Exception | None = None
        self._fence_error: Exception | None = None
        self._ensure_error: Exception | None = None
        self._fail_error: Exception | None = None
        self.claim_calls: list[dict] = []
        self.renew_calls: list[dict] = []
        self.fence_calls: list[dict] = []
        self.ensure_calls: list[dict] = []
        self.fail_calls: list[dict] = []

    def claim_for_execution(self, project_id, review_run_id, token, stale_before):
        self.events.append(f"claim:{review_run_id}")
        self.claim_calls.append({"token": token, "stale_before": stale_before})
        if self._claim_error:
            raise self._claim_error
        return None  # entity not used by coordinator

    def renew_execution_lease(self, project_id, review_run_id, processing_token):
        self.events.append(f"renew:{review_run_id}")
        self.renew_calls.append({"token": processing_token})
        if self._renew_error:
            raise self._renew_error
        return None

    def fence_execution_lease(self, project_id, review_run_id, processing_token):
        self.events.append(f"fence:{review_run_id}")
        self.fence_calls.append({"token": processing_token})
        if self._fence_error:
            raise self._fence_error
        return None

    def ensure_awaiting_review(self, project_id, review_run_id, processing_token):
        self.events.append(f"ensure:{review_run_id}")
        self.ensure_calls.append({"token": processing_token})
        if self._ensure_error:
            raise self._ensure_error
        return None

    def fail_execution(self, project_id, review_run_id, token, error_code, error_message):
        self.events.append(f"fail:{review_run_id}")
        self.fail_calls.append(
            {
                "token": token,
                "error_code": error_code,
                "error_message": error_message,
            }
        )
        if self._fail_error:
            raise self._fail_error
        return None


class _FakeUoW:
    def __init__(self, review_runs: _FakeReviewRunRepo, events: list[str]):
        self.review_runs = review_runs
        self._events = events
        self.committed = False

    def __enter__(self):
        self._events.append("uow_enter")
        return self

    def __exit__(self, *args):
        self._events.append("uow_exit")

    def commit(self):
        self._events.append("uow_commit")
        self.committed = True

    def rollback(self):
        self._events.append("uow_rollback")


class _FakeUoWFactory:
    def __init__(self):
        self.events: list[str] = []
        self._rr = _FakeReviewRunRepo(self.events)
        self.uows: list[_FakeUoW] = []

    @property
    def review_runs(self) -> _FakeReviewRunRepo:
        return self._rr

    def __call__(self):
        uow = _FakeUoW(self._rr, self.events)
        self.uows.append(uow)
        return uow


# ------------------------------------------------------------------ #
# Stub B3c / B3d
# ------------------------------------------------------------------ #


class _StubExtractService:
    def __init__(self, result=None, error=None):
        self._result = result
        self._error = error
        self.execute_calls = 0

    def execute(self, input):
        self.execute_calls += 1
        if self._error:
            raise self._error
        if self._result is not None:
            return self._result
        raise RuntimeError("StubExtractService 未配置 result")


class _StubPersistService:
    def __init__(self, result=None, error=None):
        self._result = result
        self._error = error
        self.execute_calls = 0
        self.execute_claimed_calls = 0
        self.last_claimed_token: UUID | None = None

    def execute(self, extraction_result):
        self.execute_calls += 1
        if self._error:
            raise self._error
        if self._result is not None:
            return self._result
        raise RuntimeError("StubPersistService 未配置 result")

    def execute_claimed(self, extraction_result, processing_token):
        self.execute_claimed_calls += 1
        self.last_claimed_token = processing_token
        if self._error:
            raise self._error
        if self._result is not None:
            return self._result
        raise RuntimeError("StubPersistService 未配置 result")


# ------------------------------------------------------------------ #
# Shared factories
# ------------------------------------------------------------------ #


def _make_extraction_result(project_id=None, review_run_id=None):
    from reqpilot.application.ai.candidate_mapping import (
        CandidateHandle,
        HandledRequirementCandidate,
        RequirementCandidateCatalog,
    )
    from reqpilot.application.ai.citation_mapping import CitationCatalog
    from reqpilot.application.ai.schemas import RequirementType, RiskLevel

    pid = project_id or uuid4()
    rid = review_run_id or uuid4()
    ev = Evidence(
        project_id=pid,
        review_run_id=rid,
        document_id=uuid4(),
        document_version_id=uuid4(),
        chunk_id=uuid4(),
        chunk_index=0,
        text_snapshot="ev text",
        reference_snapshot="ref",
        source_type="pdf",
    )
    catalog = CitationCatalog.from_evidence_list([ev], pid, rid)
    candidate = HandledRequirementCandidate(
        handle=CandidateHandle("R1"),
        title="需求",
        requirement_type=RequirementType.FUNCTIONAL,
        risk_level=RiskLevel.MEDIUM,
        citation_handles=(catalog.bindings[0].handle,),
        resolved_evidence_ids=(ev.id,),
    )
    cand_catalog = RequirementCandidateCatalog(
        candidates=(candidate,),
        project_id=pid,
        review_run_id=rid,
        evidence_sufficient=True,
    )
    return ExtractionResult(
        candidate_catalog=cand_catalog,
        citation_catalog=catalog,
        canonical_evidence=(ev,),
        degradations=(),
        selected_document_version_ids=(uuid4(),),
    )


def _make_empty_extraction_result(project_id=None, review_run_id=None):
    from reqpilot.application.ai.candidate_mapping import RequirementCandidateCatalog
    from reqpilot.application.ai.citation_mapping import CitationCatalog

    pid = project_id or uuid4()
    rid = review_run_id or uuid4()
    return ExtractionResult(
        candidate_catalog=RequirementCandidateCatalog(
            candidates=(),
            project_id=pid,
            review_run_id=rid,
            evidence_sufficient=False,
            insufficient_evidence_reason="not enough",
        ),
        citation_catalog=CitationCatalog.from_evidence_list([], pid, rid),
        canonical_evidence=(),
        degradations=(),
        selected_document_version_ids=(),
    )


def _make_persistence_result():
    from reqpilot.application.ai.candidate_mapping import CandidateHandle

    return PersistenceResult(
        bindings=(
            PersistedCandidateBinding(
                candidate_handle=CandidateHandle("R1"),
                requirement_id=uuid4(),
                requirement_version_id=uuid4(),
                created=True,
            ),
        )
    )


def _make_empty_persistence_result():
    return PersistenceResult(bindings=())


# ------------------------------------------------------------------ #
# Tests: Claim
# ------------------------------------------------------------------ #


class TestClaim:
    def test_claim_pending_returns_lease(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        extract = _StubExtractService()
        persist = _StubPersistService()
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )

        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        assert isinstance(lease, ReviewExecutionLease)
        assert lease.project_id == pid
        assert lease.review_run_id == rid
        assert isinstance(lease.processing_token, UUID)
        assert len(factory.review_runs.claim_calls) == 1

    def test_claim_failed_returns_lease(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        extract = _StubExtractService()
        persist = _StubPersistService()
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        # claim_for_execution works for FAILED state (repo-level logic)
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))
        assert isinstance(lease, ReviewExecutionLease)

    def test_claim_failure_no_fail_called(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        factory.review_runs._claim_error = IllegalStateTransitionError("blocked")
        extract = _StubExtractService()
        persist = _StubPersistService()
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )

        with pytest.raises(IllegalStateTransitionError):
            svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        assert len(factory.review_runs.fail_calls) == 0

    def test_claim_not_found_no_fail(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        factory.review_runs._claim_error = NotFoundError("gone")
        extract = _StubExtractService()
        persist = _StubPersistService()
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )

        with pytest.raises(NotFoundError):
            svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        assert len(factory.review_runs.fail_calls) == 0


# ------------------------------------------------------------------ #
# Tests: Entry renew
# ------------------------------------------------------------------ #


class TestEntryRenew:
    def test_entry_renew_called_before_b3c(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        extract = _StubExtractService(result=_make_extraction_result(pid, rid))
        persist = _StubPersistService(result=_make_persistence_result())
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        svc.execute_claimed(lease)

        assert len(factory.review_runs.renew_calls) == 1
        assert extract.execute_calls == 1

    def test_entry_renew_failure_no_b3c_no_b3d_no_fail(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        factory.review_runs._renew_error = StaleProcessingConflictError("stale")
        extract = _StubExtractService(result=_make_extraction_result(pid, rid))
        persist = _StubPersistService(result=_make_persistence_result())
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        with pytest.raises(StaleProcessingConflictError):
            svc.execute_claimed(lease)

        assert extract.execute_calls == 0
        assert persist.execute_claimed_calls == 0
        assert len(factory.review_runs.fail_calls) == 0


# ------------------------------------------------------------------ #
# Tests: Normal flow
# ------------------------------------------------------------------ #


class TestNormalFlow:
    def test_full_flow_returns_awaiting_result(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        extract = _StubExtractService(result=_make_extraction_result(pid, rid))
        persist = _StubPersistService(result=_make_persistence_result())
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        result = svc.execute_claimed(lease)

        assert isinstance(result, ExecuteReviewRunResult)
        assert result.resulting_status == ReviewRunStatus.AWAITING_REVIEW
        assert extract.execute_calls == 1
        assert persist.execute_claimed_calls == 1
        assert len(factory.review_runs.ensure_calls) == 1
        assert not hasattr(result, "processing_token")
        assert not hasattr(result, "token")
        assert not hasattr(result, "lease")

    def test_result_has_no_token_or_lease(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        extract = _StubExtractService(result=_make_extraction_result(pid, rid))
        persist = _StubPersistService(result=_make_persistence_result())
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))
        result = svc.execute_claimed(lease)

        for attr in ("processing_token", "token", "lease", "error_code", "error_message"):
            assert not hasattr(result, attr), f"result should not have {attr}"


# ------------------------------------------------------------------ #
# Tests: Insufficient evidence
# ------------------------------------------------------------------ #


class TestInsufficient:
    def test_insufficient_still_calls_b3d_and_returns_awaiting(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        extract = _StubExtractService(result=_make_empty_extraction_result(pid, rid))
        persist = _StubPersistService(result=_make_empty_persistence_result())
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        result = svc.execute_claimed(lease)

        assert result.resulting_status == ReviewRunStatus.AWAITING_REVIEW
        assert persist.execute_claimed_calls == 1
        assert result.persistence_result.bindings == ()


# ------------------------------------------------------------------ #
# Tests: B3c failure
# ------------------------------------------------------------------ #


class TestB3cFailure:
    def test_extraction_failure_calls_fail_and_re_raises(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        extract = _StubExtractService(error=ModelTransientError("timeout"))
        persist = _StubPersistService(result=_make_persistence_result())
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        with pytest.raises(ModelTransientError):
            svc.execute_claimed(lease)

        assert len(factory.review_runs.fail_calls) == 1
        assert factory.review_runs.fail_calls[0]["error_code"] == ERROR_CODE_EXTRACTION_FAILED
        assert persist.execute_claimed_calls == 0


# ------------------------------------------------------------------ #
# Tests: B3d failure
# ------------------------------------------------------------------ #


class TestB3dFailure:
    def test_persistence_failure_calls_fail_and_re_raises(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        extract = _StubExtractService(result=_make_extraction_result(pid, rid))
        persist = _StubPersistService(error=RuntimeError("db fail"))
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        with pytest.raises(RuntimeError):
            svc.execute_claimed(lease)

        assert len(factory.review_runs.fail_calls) == 1
        assert factory.review_runs.fail_calls[0]["error_code"] == ERROR_CODE_PERSISTENCE_FAILED


# ------------------------------------------------------------------ #
# Tests: Stale ownership (no fail_execution called)
# ------------------------------------------------------------------ #


class TestStaleOwnership:
    def test_entry_renew_stale_no_fail(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        factory.review_runs._renew_error = StaleProcessingConflictError("stale")
        extract = _StubExtractService(result=_make_extraction_result(pid, rid))
        persist = _StubPersistService(result=_make_persistence_result())
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        with pytest.raises(StaleProcessingConflictError):
            svc.execute_claimed(lease)

        assert len(factory.review_runs.fail_calls) == 0

    def test_b3d_stale_fence_no_fail(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        factory.review_runs._fence_error = StaleProcessingConflictError("stale fence")
        extract = _StubExtractService(result=_make_extraction_result(pid, rid))
        persist = _StubPersistService(error=StaleProcessingConflictError("stale fence"))
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        with pytest.raises(StaleProcessingConflictError):
            svc.execute_claimed(lease)

        assert len(factory.review_runs.fail_calls) == 0

    def test_ensure_stale_no_fail(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        factory.review_runs._ensure_error = StaleProcessingConflictError("stale ensure")
        extract = _StubExtractService(result=_make_extraction_result(pid, rid))
        persist = _StubPersistService(result=_make_persistence_result())
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        with pytest.raises(StaleProcessingConflictError):
            svc.execute_claimed(lease)

        assert len(factory.review_runs.fail_calls) == 0


# ------------------------------------------------------------------ #
# Tests: Double failure
# ------------------------------------------------------------------ #


class TestDoubleFailure:
    def test_fail_success_re_raises_primary(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        extract = _StubExtractService(error=ModelTransientError("timeout"))
        persist = _StubPersistService(result=_make_persistence_result())
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        with pytest.raises(ModelTransientError) as exc_info:
            svc.execute_claimed(lease)

        assert exc_info.value.__cause__ is None

    def test_fail_ordinary_failure_raises_state_from_primary(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        factory.review_runs._fail_error = RuntimeError("db dead")
        extract = _StubExtractService(error=ModelTransientError("timeout"))
        persist = _StubPersistService(result=_make_persistence_result())
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        with pytest.raises(RuntimeError) as exc_info:
            svc.execute_claimed(lease)

        assert isinstance(exc_info.value.__cause__, ModelTransientError)

    def test_fail_stale_raises_stale_from_primary(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        factory.review_runs._fail_error = StaleProcessingConflictError("stale fail")
        extract = _StubExtractService(error=ModelTransientError("timeout"))
        persist = _StubPersistService(result=_make_persistence_result())
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        with pytest.raises(StaleProcessingConflictError) as exc_info:
            svc.execute_claimed(lease)

        assert isinstance(exc_info.value.__cause__, ModelTransientError)


# ------------------------------------------------------------------ #
# Tests: B3c NotFound after claim
# ------------------------------------------------------------------ #


class TestB3cNotFoundAfterClaim:
    def test_b3c_not_found_calls_fail_and_re_raises(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        extract = _StubExtractService(error=NotFoundError("run gone"))
        persist = _StubPersistService(result=_make_persistence_result())
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        with pytest.raises(NotFoundError):
            svc.execute_claimed(lease)

        assert len(factory.review_runs.fail_calls) == 1


# ------------------------------------------------------------------ #
# Tests: Finalization failure
# ------------------------------------------------------------------ #


class TestFinalizationFailure:
    def test_finalization_failure_no_fail_called(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        factory.review_runs._ensure_error = RuntimeError("tx fail")
        extract = _StubExtractService(result=_make_extraction_result(pid, rid))
        persist = _StubPersistService(result=_make_persistence_result())
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))

        with pytest.raises(RuntimeError):
            svc.execute_claimed(lease)

        assert len(factory.review_runs.fail_calls) == 0
        assert persist.execute_claimed_calls == 1

    def test_finalize_to_awaiting_review_only_calls_ensure(self):
        pid, rid = uuid4(), uuid4()
        factory = _FakeUoWFactory()
        extract = _StubExtractService()
        persist = _StubPersistService()
        svc = ExecuteReviewRunService(
            uow_factory=factory,
            extract_service=extract,
            persist_service=persist,
            stale_timeout=_STALE,
        )
        lease = svc.claim(ExecuteReviewRunInput(project_id=pid, review_run_id=rid))
        factory.review_runs._ensure_error = None  # reset after claim

        result = svc.finalize_to_awaiting_review(lease)

        assert result == ReviewRunStatus.AWAITING_REVIEW
        assert len(factory.review_runs.ensure_calls) == 1
        assert extract.execute_calls == 0
        assert persist.execute_claimed_calls == 0
        assert len(factory.review_runs.fail_calls) == 0


# ------------------------------------------------------------------ #
# Tests: Lease repr check
# ------------------------------------------------------------------ #


class TestLeaseRepr:
    def test_lease_repr_no_token(self):
        lease = ReviewExecutionLease(
            project_id=uuid4(),
            review_run_id=uuid4(),
            processing_token=uuid4(),
        )
        assert "processing_token" not in repr(lease)
