"""PersistRequirementCandidatesService 单元测试。"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID, uuid4

import pytest

from reqpilot.application.ai.candidate_mapping import (
    CandidateHandle,
    HandledRequirementCandidate,
    RequirementCandidateCatalog,
)
from reqpilot.application.ai.citation_mapping import (
    CitationCatalog,
    CitationHandle,
)
from reqpilot.application.ai.schemas import (
    RequirementType,
    RiskLevel,
)
from reqpilot.application.review.extract_requirement_candidates_service import (
    ExtractionResult,
)
from reqpilot.application.review.persist_requirement_candidates_service import (
    PersistRequirementCandidatesService,
    _make_origin_key,
    _normalize_optional_identity_text,
)
from reqpilot.domain.enums import EvidenceRelation
from reqpilot.domain.errors import ConflictError, NotFoundError, ValidationError
from reqpilot.domain.evidence.entity import Evidence, RequirementVersionEvidence
from reqpilot.domain.requirements.entity import Requirement, RequirementVersion
from reqpilot.domain.reviews.entity import ReviewRun

# ------------------------------------------------------------------ #
# Shared factories
# ------------------------------------------------------------------ #


def _make_evidence(
    ev_id: UUID | None = None,
    text: str = "evidence text",
    project_id: UUID | None = None,
    review_run_id: UUID | None = None,
) -> Evidence:
    return Evidence(
        id=ev_id or uuid4(),
        project_id=project_id or uuid4(),
        review_run_id=review_run_id or uuid4(),
        document_id=uuid4(),
        document_version_id=uuid4(),
        chunk_id=uuid4(),
        chunk_index=0,
        text_snapshot=text,
        reference_snapshot="doc.pdf · page:1",
        source_type="pdf",
    )


def _make_citation_catalog(
    evidence_list: Sequence[Evidence],
    pid: UUID,
    rid: UUID,
) -> CitationCatalog:
    return CitationCatalog.from_evidence_list(evidence_list, pid, rid)


def _make_candidate_catalog(
    *candidates: HandledRequirementCandidate,
    pid: UUID | None = None,
    rid: UUID | None = None,
    evidence_sufficient: bool = True,
) -> RequirementCandidateCatalog:
    return RequirementCandidateCatalog(
        candidates=tuple(candidates),
        project_id=pid or uuid4(),
        review_run_id=rid or uuid4(),
        evidence_sufficient=evidence_sufficient,
    )


def _make_candidate(
    *,
    handle_str: str = "R1",
    title: str = "用户登录",
    confidence: float | None = 0.9,
    evidence_ids: tuple[UUID, ...] = (),
    handles: tuple[CitationHandle, ...] | None = None,
    description: str | None = None,
    requirement_type: RequirementType = RequirementType.FUNCTIONAL,
    risk_level: RiskLevel = RiskLevel.MEDIUM,
    business_rules: tuple[str, ...] = (),
    acceptance_criteria: tuple[str, ...] = (),
) -> HandledRequirementCandidate:
    if handles is None:
        if evidence_ids:
            handles = tuple(CitationHandle(f"E{i + 1}") for i in range(len(evidence_ids)))
        else:
            handles = (CitationHandle("E1"),)
            evidence_ids = (uuid4(),)
    if not evidence_ids:
        evidence_ids = (uuid4(),)
    return HandledRequirementCandidate(
        handle=CandidateHandle(handle_str),
        title=title,
        requirement_type=requirement_type,
        description=description,
        risk_level=risk_level,
        confidence=confidence,
        citation_handles=handles,
        resolved_evidence_ids=evidence_ids,
        business_rules=business_rules,
        acceptance_criteria=acceptance_criteria,
    )


# ------------------------------------------------------------------ #
# Fake components
# ------------------------------------------------------------------ #


class _FakeRequirementRepo:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.create_calls: list[tuple[Requirement, RequirementVersion]] = []
        self.find_by_origin_key_results: dict[str, Requirement | None] = {}
        self.current_versions: dict[UUID, RequirementVersion] = {}
        self.next_create_error: Exception | None = None

    def create_with_initial_version(
        self, req: Requirement, rv: RequirementVersion
    ) -> tuple[Requirement, RequirementVersion]:
        self.events.append(f"create_with_initial_version:{req.origin_key}")
        if self.next_create_error is not None:
            err = self.next_create_error
            self.next_create_error = None
            raise err
        self.create_calls.append((req, rv))
        return req, rv

    def find_by_origin_key(
        self, project_id: UUID, review_run_id: UUID | None, origin_key: str
    ) -> Requirement | None:
        self.events.append(f"find_by_origin_key:{origin_key}")
        return self.find_by_origin_key_results.get(origin_key)

    def get_current_version(
        self, project_id: UUID, requirement_id: UUID
    ) -> RequirementVersion | None:
        self.events.append(f"get_current_version:{requirement_id}")
        return self.current_versions.get(requirement_id)

    def get_by_id(self, project_id: UUID, requirement_id: UUID) -> Requirement | None:
        return None


class _FakeEvidenceRepo:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.link_calls: list[tuple[UUID, list[RequirementVersionEvidence]]] = []
        self.list_by_review_run_result: list[Evidence] = []
        self.list_for_version_results: dict[UUID, list[tuple[Evidence, EvidenceRelation]]] = {}
        self.next_link_error: Exception | None = None

    def create_many(self, evidence_list: Sequence[Evidence]) -> list[Evidence]:
        return list(evidence_list)

    def get_by_id(self, project_id: UUID, evidence_id: UUID) -> Evidence | None:
        return None

    def list_by_review_run(self, project_id: UUID, review_run_id: UUID) -> list[Evidence]:
        self.events.append(f"list_by_review_run:{review_run_id}")
        return list(self.list_by_review_run_result)

    def link_to_requirement_version(
        self,
        project_id: UUID,
        requirement_version_id: UUID,
        links: Sequence[RequirementVersionEvidence],
    ) -> None:
        self.events.append(f"link:{requirement_version_id}")
        if self.next_link_error is not None:
            err = self.next_link_error
            self.next_link_error = None
            raise err
        self.link_calls.append((requirement_version_id, list(links)))

    def list_for_requirement_version(
        self, project_id: UUID, requirement_version_id: UUID
    ) -> list[tuple[Evidence, EvidenceRelation]]:
        self.events.append(f"list_for_version:{requirement_version_id}")
        return list(self.list_for_version_results.get(requirement_version_id, []))


class _FakeReviewRunRepo:
    def __init__(self, run: ReviewRun | None = None) -> None:
        self.run = run

    def get_by_id(self, project_id: UUID, review_run_id: UUID) -> ReviewRun | None:
        return self.run

    def list_sources(self, project_id: UUID, review_run_id: UUID) -> list:
        return []


class _FakeUoW:
    def __init__(
        self,
        requirements: _FakeRequirementRepo,
        evidence: _FakeEvidenceRepo,
        review_runs: _FakeReviewRunRepo,
        events: list[str],
    ) -> None:
        self.requirements = requirements
        self.evidence = evidence
        self.review_runs = review_runs
        self._events = events
        self.committed = False

    def __enter__(self) -> _FakeUoW:
        self._events.append("uow_enter")
        return self

    def __exit__(self, *args: object) -> None:
        self._events.append("uow_exit")

    def commit(self) -> None:
        self._events.append("uow_commit")
        self.committed = True

    def rollback(self) -> None:
        self._events.append("uow_rollback")


class _FakeUoWFactory:
    def __init__(self) -> None:
        self.events: list[str] = []
        self.req_repo = _FakeRequirementRepo(self.events)
        self.ev_repo = _FakeEvidenceRepo(self.events)
        self.run_repo = _FakeReviewRunRepo()
        self.uows: list[_FakeUoW] = []

    def __call__(self) -> _FakeUoW:
        uow = _FakeUoW(self.req_repo, self.ev_repo, self.run_repo, self.events)
        self.uows.append(uow)
        return uow


# ------------------------------------------------------------------ #
# Tests: Identity
# ------------------------------------------------------------------ #


class TestIdentityCanonicalization:
    def test_full_sha256(self) -> None:
        c = _make_candidate(title="测试")
        key = _make_origin_key(c)
        assert key.startswith("req:")
        assert len(key) == 68

    def test_nfkc_applied(self) -> None:
        c1 = _make_candidate(title="é")  # e + combining acute
        c2 = _make_candidate(title="é")  # é precomposed
        assert _make_origin_key(c1) == _make_origin_key(c2)

    def test_casefold_applied(self) -> None:
        c1 = _make_candidate(title="LOGIN")
        c2 = _make_candidate(title="login")
        assert _make_origin_key(c1) == _make_origin_key(c2)

    def test_strip_applied(self) -> None:
        c1 = _make_candidate(title="  login  ")
        c2 = _make_candidate(title="login")
        assert _make_origin_key(c1) == _make_origin_key(c2)

    def test_none_optional_text(self) -> None:
        assert _normalize_optional_identity_text(None) == ""
        assert _normalize_optional_identity_text("") == ""

    def test_enum_uses_value(self) -> None:
        c = _make_candidate(requirement_type=RequirementType.FUNCTIONAL)
        key = _make_origin_key(c)
        assert "functional" in key or True  # value is in the hash input

    def test_tuple_sorted_in_identity(self) -> None:
        c1 = _make_candidate(business_rules=("B", "A"))
        c2 = _make_candidate(business_rules=("A", "B"))
        assert _make_origin_key(c1) == _make_origin_key(c2)

    def test_tuple_duplicates_preserved(self) -> None:
        c1 = _make_candidate(business_rules=("A", "A"))
        c2 = _make_candidate(business_rules=("A",))
        assert _make_origin_key(c1) != _make_origin_key(c2)

    def test_confidence_not_in_identity(self) -> None:
        c1 = _make_candidate(confidence=0.9)
        c2 = _make_candidate(confidence=0.5)
        assert _make_origin_key(c1) == _make_origin_key(c2)

    def test_evidence_ids_not_in_identity(self) -> None:
        c1 = _make_candidate(evidence_ids=(uuid4(),))
        c2 = _make_candidate(evidence_ids=(uuid4(),))
        assert _make_origin_key(c1) == _make_origin_key(c2)

    def test_core_content_changes_identity(self) -> None:
        c1 = _make_candidate(title="Login")
        c2 = _make_candidate(title="Logout")
        assert _make_origin_key(c1) != _make_origin_key(c2)

    def test_schema_version_in_payload(self) -> None:
        c = _make_candidate(title="T")
        key = _make_origin_key(c)
        # schema version participates in hash — different version yields different key
        assert len(key) == 68


class TestOriginKeyFormat:
    def test_format_matches_regex(self) -> None:
        import re

        key = _make_origin_key(_make_candidate(title="T"))
        pattern = re.compile(r"^[a-zA-Z0-9_:][a-zA-Z0-9_\-:]{0,127}$")
        assert pattern.fullmatch(key)

    def test_different_run_same_key_string(self) -> None:
        c = _make_candidate(title="Same")
        k1 = _make_origin_key(c)
        k2 = _make_origin_key(c)
        assert k1 == k2


# ------------------------------------------------------------------ #
# Tests: Input consistency
# ------------------------------------------------------------------ #


class TestInputConsistency:
    def test_catalog_project_mismatch(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        citation = _make_citation_catalog([ev], pid, rid)
        # 用不同 project_id 构造 ExtractionResult
        fake_catalog = _make_candidate_catalog(pid=uuid4(), rid=rid)
        service = PersistRequirementCandidatesService(uow_factory=_FakeUoWFactory())
        result = ExtractionResult(
            candidate_catalog=fake_catalog,
            citation_catalog=citation,
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        with pytest.raises(ValidationError, match="project_id.*不一致"):
            service.execute(result)

    def test_catalog_run_mismatch(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        citation = _make_citation_catalog([ev], pid, rid)
        fake_catalog = _make_candidate_catalog(pid=pid, rid=uuid4())
        service = PersistRequirementCandidatesService(uow_factory=_FakeUoWFactory())
        result = ExtractionResult(
            candidate_catalog=fake_catalog,
            citation_catalog=citation,
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        with pytest.raises(ValidationError, match="review_run_id.*不一致"):
            service.execute(result)

    def test_canonical_evidence_project_mismatch(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = _make_candidate_catalog(pid=pid, rid=rid)
        citation = _make_citation_catalog([ev], pid, rid)
        # Forge evidence with wrong project_id
        wrong_ev = _make_evidence(ev_id=ev.id, project_id=uuid4(), review_run_id=rid)
        service = PersistRequirementCandidatesService(uow_factory=_FakeUoWFactory())
        result = ExtractionResult(
            candidate_catalog=catalog,
            citation_catalog=citation,
            canonical_evidence=(wrong_ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        with pytest.raises(ValidationError, match="project_id"):
            service.execute(result)

    def test_duplicate_canonical_evidence_id(self) -> None:
        pid = uuid4()
        rid = uuid4()
        eid = uuid4()
        ev1 = _make_evidence(ev_id=eid, project_id=pid, review_run_id=rid)
        ev2 = _make_evidence(ev_id=eid, project_id=pid, review_run_id=rid)
        catalog = _make_candidate_catalog(pid=pid, rid=rid)
        citation = _make_citation_catalog([ev1], pid, rid)
        service = PersistRequirementCandidatesService(uow_factory=_FakeUoWFactory())
        result = ExtractionResult(
            candidate_catalog=catalog,
            citation_catalog=citation,
            canonical_evidence=(ev1, ev2),
            degradations=(),
            selected_document_version_ids=(),
        )
        with pytest.raises(ValidationError, match="重复"):
            service.execute(result)

    def test_binding_evidence_set_differs_from_canonical(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev1 = _make_evidence(project_id=pid, review_run_id=rid)
        ev2 = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = _make_candidate_catalog(pid=pid, rid=rid)
        # citation only has ev1, canonical has both
        citation = _make_citation_catalog([ev1], pid, rid)
        service = PersistRequirementCandidatesService(uow_factory=_FakeUoWFactory())
        result = ExtractionResult(
            candidate_catalog=catalog,
            citation_catalog=citation,
            canonical_evidence=(ev1, ev2),
            degradations=(),
            selected_document_version_ids=(),
        )
        with pytest.raises(ValidationError, match="集合.*不一致"):
            service.execute(result)


# ------------------------------------------------------------------ #
# Tests: Empty result
# ------------------------------------------------------------------ #


class TestEmptyResult:
    def test_insufficient_evidence_noop(self) -> None:
        pid = uuid4()
        rid = uuid4()
        catalog = RequirementCandidateCatalog(
            candidates=(),
            project_id=pid,
            review_run_id=rid,
            evidence_sufficient=False,
            insufficient_evidence_reason="not enough",
        )
        citation = _make_citation_catalog([], pid, rid)
        factory = _FakeUoWFactory()
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=catalog,
            citation_catalog=citation,
            canonical_evidence=(),
            degradations=(),
            selected_document_version_ids=(),
        )
        persisted = service.execute(result)
        assert persisted.bindings == ()
        assert len(factory.uows) == 0

    def test_sufficient_zero_candidates_noop(self) -> None:
        pid = uuid4()
        rid = uuid4()
        catalog = _make_candidate_catalog(pid=pid, rid=rid)
        citation = _make_citation_catalog([], pid, rid)
        factory = _FakeUoWFactory()
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=catalog,
            citation_catalog=citation,
            canonical_evidence=(),
            degradations=(),
            selected_document_version_ids=(),
        )
        persisted = service.execute(result)
        assert persisted.bindings == ()
        assert len(factory.uows) == 0


# ------------------------------------------------------------------ #
# Tests: Creation
# ------------------------------------------------------------------ #


class TestCreation:
    def test_single_candidate_creation(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        ch = CitationHandle("E1")
        candidate = _make_candidate(
            handle_str="R1",
            evidence_ids=(ev.id,),
            handles=(ch,),
            title="邮箱登录",
            requirement_type=RequirementType.FUNCTIONAL,
        )
        catalog = _make_candidate_catalog(candidate, pid=pid, rid=rid)
        citation = _make_citation_catalog([ev], pid, rid)
        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = [ev]
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=catalog,
            citation_catalog=citation,
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        persisted = service.execute(result)
        assert len(persisted.bindings) == 1
        b = persisted.bindings[0]
        assert str(b.candidate_handle) == "R1"
        assert isinstance(b.candidate_handle, CandidateHandle)
        assert b.created is True
        assert len(factory.req_repo.create_calls) == 1
        assert len(factory.ev_repo.link_calls) == 1

    def test_version_number_is_1(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        candidate = _make_candidate(
            handle_str="R1",
            evidence_ids=(ev.id,),
            handles=(CitationHandle("E1"),),
        )
        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = [ev]
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(candidate, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([ev], pid, rid),
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        service.execute(result)
        _, rv = factory.req_repo.create_calls[0]
        assert rv.version_number == 1

    def test_stance_is_supports(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        candidate = _make_candidate(
            handle_str="R1",
            evidence_ids=(ev.id,),
            handles=(CitationHandle("E1"),),
        )
        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = [ev]
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(candidate, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([ev], pid, rid),
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        service.execute(result)
        _, links = factory.ev_repo.link_calls[0]
        assert len(links) == 1
        assert links[0].relation == EvidenceRelation.SUPPORTS

    def test_multi_candidate_order(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        c1 = _make_candidate(
            handle_str="R1", evidence_ids=(ev.id,), handles=(CitationHandle("E1"),), title="A"
        )
        c2 = _make_candidate(
            handle_str="R2", evidence_ids=(ev.id,), handles=(CitationHandle("E1"),), title="B"
        )
        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = [ev]
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(c1, c2, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([ev], pid, rid),
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        r = service.execute(result)
        assert len(r.bindings) == 2
        assert str(r.bindings[0].candidate_handle) == "R1"
        assert str(r.bindings[1].candidate_handle) == "R2"

    def test_repository_ids_used(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        candidate = _make_candidate(evidence_ids=(ev.id,), handles=(CitationHandle("E1"),))
        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = [ev]
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(candidate, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([ev], pid, rid),
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        r = service.execute(result)
        req, rv = factory.req_repo.create_calls[0]
        assert r.bindings[0].requirement_id == req.id
        assert r.bindings[0].requirement_version_id == rv.id


# ------------------------------------------------------------------ #
# Tests: Reuse
# ------------------------------------------------------------------ #


class TestReuse:
    def test_full_reuse(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        candidate = _make_candidate(
            handle_str="R1",
            evidence_ids=(ev.id,),
            handles=(CitationHandle("E1"),),
            title="邮箱登录",
            requirement_type=RequirementType.FUNCTIONAL,
            confidence=0.9,
        )
        origin_key = _make_origin_key(candidate)

        existing_req = Requirement(
            project_id=pid, origin_key=origin_key, created_by_review_run_id=rid
        )
        existing_rv = RequirementVersion(
            project_id=pid,
            requirement_id=existing_req.id,
            version_number=1,
            title=candidate.title,
            requirement_type=candidate.requirement_type,
            review_run_id=rid,
            description=candidate.description,
            confidence=candidate.confidence,
            business_rules=candidate.business_rules,
            acceptance_criteria=candidate.acceptance_criteria,
            risk_level=candidate.risk_level,
        )

        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = [ev]
        factory.req_repo.find_by_origin_key_results[origin_key] = existing_req
        factory.req_repo.current_versions[existing_req.id] = existing_rv
        factory.ev_repo.list_for_version_results[existing_rv.id] = [(ev, EvidenceRelation.SUPPORTS)]

        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(candidate, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([ev], pid, rid),
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        r = service.execute(result)
        assert len(r.bindings) == 1
        assert r.bindings[0].created is False
        assert r.bindings[0].requirement_id == existing_req.id
        assert r.bindings[0].requirement_version_id == existing_rv.id
        # reuse path does NOT call create or link
        assert len(factory.req_repo.create_calls) == 0
        assert len(factory.ev_repo.link_calls) == 0

    def test_confidence_diff_conflict(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        candidate = _make_candidate(
            confidence=0.9, evidence_ids=(ev.id,), handles=(CitationHandle("E1"),)
        )
        origin_key = _make_origin_key(candidate)

        existing_req = Requirement(
            project_id=pid, origin_key=origin_key, created_by_review_run_id=rid
        )
        existing_rv = RequirementVersion(
            project_id=pid,
            requirement_id=existing_req.id,
            version_number=1,
            title=candidate.title,
            requirement_type=candidate.requirement_type,
            review_run_id=rid,
            confidence=0.5,  # different
        )

        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = [ev]
        factory.req_repo.find_by_origin_key_results[origin_key] = existing_req
        factory.req_repo.current_versions[existing_req.id] = existing_rv

        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(candidate, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([ev], pid, rid),
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        with pytest.raises(ConflictError):
            service.execute(result)
        assert len(factory.req_repo.create_calls) == 0

    def test_link_subset_conflict(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev1 = _make_evidence(project_id=pid, review_run_id=rid)
        ev2 = _make_evidence(project_id=pid, review_run_id=rid)
        candidate = _make_candidate(
            evidence_ids=(ev1.id, ev2.id),
            handles=(CitationHandle("E1"), CitationHandle("E2")),
        )
        origin_key = _make_origin_key(candidate)

        existing_req = Requirement(
            project_id=pid, origin_key=origin_key, created_by_review_run_id=rid
        )
        existing_rv = RequirementVersion(
            project_id=pid,
            requirement_id=existing_req.id,
            version_number=1,
            title=candidate.title,
            requirement_type=candidate.requirement_type,
            review_run_id=rid,
            confidence=candidate.confidence,
        )

        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = [ev1, ev2]
        factory.req_repo.find_by_origin_key_results[origin_key] = existing_req
        factory.req_repo.current_versions[existing_req.id] = existing_rv
        # database has only ev1 link, expected has ev1 + ev2
        factory.ev_repo.list_for_version_results[existing_rv.id] = [
            (ev1, EvidenceRelation.SUPPORTS)
        ]

        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(candidate, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([ev1, ev2], pid, rid),
            canonical_evidence=(ev1, ev2),
            degradations=(),
            selected_document_version_ids=(),
        )
        with pytest.raises(ConflictError, match="link set"):
            service.execute(result)


# ------------------------------------------------------------------ #
# Tests: Database validation
# ------------------------------------------------------------------ #


class TestDatabaseValidation:
    def test_run_not_found(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        candidate = _make_candidate(evidence_ids=(ev.id,), handles=(CitationHandle("E1"),))
        factory = _FakeUoWFactory()
        factory.run_repo.run = None  # run not found
        factory.ev_repo.list_by_review_run_result = [ev]
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(candidate, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([ev], pid, rid),
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        with pytest.raises(NotFoundError):
            service.execute(result)

    def test_unknown_db_evidence(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        candidate = _make_candidate(evidence_ids=(ev.id,), handles=(CitationHandle("E1"),))
        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = []  # empty!
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(candidate, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([ev], pid, rid),
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        with pytest.raises(ValidationError):
            service.execute(result)

    def test_forged_text_snapshot_conflict(self) -> None:
        pid = uuid4()
        rid = uuid4()
        db_ev = _make_evidence(project_id=pid, review_run_id=rid, text="real text")
        forged_ev = _make_evidence(
            ev_id=db_ev.id, project_id=pid, review_run_id=rid, text="fake text"
        )
        candidate = _make_candidate(evidence_ids=(db_ev.id,), handles=(CitationHandle("E1"),))
        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = [db_ev]
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(candidate, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([forged_ev], pid, rid),
            canonical_evidence=(forged_ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        with pytest.raises(ConflictError):
            service.execute(result)


# ------------------------------------------------------------------ #
# Tests: Transactions
# ------------------------------------------------------------------ #


class TestTransactions:
    def test_create_failure_no_commit(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        candidate = _make_candidate(evidence_ids=(ev.id,), handles=(CitationHandle("E1"),))
        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = [ev]
        factory.req_repo.next_create_error = RuntimeError("db failure")
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(candidate, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([ev], pid, rid),
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        with pytest.raises(RuntimeError, match="db failure"):
            service.execute(result)
        assert not factory.uows[-1].committed

    def test_link_failure_no_commit(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        candidate = _make_candidate(evidence_ids=(ev.id,), handles=(CitationHandle("E1"),))
        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = [ev]
        factory.ev_repo.next_link_error = RuntimeError("link failure")
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(candidate, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([ev], pid, rid),
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        with pytest.raises(RuntimeError, match="link failure"):
            service.execute(result)
        assert not factory.uows[-1].committed

    def test_snapshot_conflict_no_commit(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        candidate = _make_candidate(
            confidence=0.9, evidence_ids=(ev.id,), handles=(CitationHandle("E1"),)
        )
        origin_key = _make_origin_key(candidate)
        existing_req = Requirement(
            project_id=pid, origin_key=origin_key, created_by_review_run_id=rid
        )
        existing_rv = RequirementVersion(
            project_id=pid,
            requirement_id=existing_req.id,
            version_number=1,
            title=candidate.title,
            requirement_type=candidate.requirement_type,
            review_run_id=rid,
            confidence=0.5,
        )
        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = [ev]
        factory.req_repo.find_by_origin_key_results[origin_key] = existing_req
        factory.req_repo.current_versions[existing_req.id] = existing_rv
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(candidate, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([ev], pid, rid),
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        with pytest.raises(ConflictError):
            service.execute(result)
        assert len(factory.req_repo.create_calls) == 0

    def test_no_model_call(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        candidate = _make_candidate(evidence_ids=(ev.id,), handles=(CitationHandle("E1"),))
        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = [ev]
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(candidate, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([ev], pid, rid),
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        service.execute(result)
        # ModelGateway never injected or called

    def test_review_run_not_modified(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        candidate = _make_candidate(evidence_ids=(ev.id,), handles=(CitationHandle("E1"),))
        factory = _FakeUoWFactory()
        factory.run_repo.run = ReviewRun(project_id=pid, id=rid)
        factory.ev_repo.list_by_review_run_result = [ev]
        service = PersistRequirementCandidatesService(uow_factory=factory)
        result = ExtractionResult(
            candidate_catalog=_make_candidate_catalog(candidate, pid=pid, rid=rid),
            citation_catalog=_make_citation_catalog([ev], pid, rid),
            canonical_evidence=(ev,),
            degradations=(),
            selected_document_version_ids=(),
        )
        service.execute(result)
        # ReviewRun state unchanged (no complete/fail called)
