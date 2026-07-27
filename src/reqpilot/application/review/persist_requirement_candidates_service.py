"""PersistRequirementCandidatesService：持久化 Requirement + RequirementVersion + Evidence links。

P5-B3d。
不调用 ModelGateway、不修改 ReviewRun 状态、不进入 LangGraph。
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from reqpilot.application.ai.candidate_mapping import (
    CandidateHandle,
    HandledRequirementCandidate,
    RequirementCandidateCatalog,
)
from reqpilot.application.ai.citation_mapping import CitationCatalog
from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.application.review.extract_requirement_candidates_service import (
    ExtractionResult,
)
from reqpilot.domain.enums import EvidenceRelation
from reqpilot.domain.errors import ConflictError, NotFoundError, ValidationError
from reqpilot.domain.evidence.entity import Evidence, RequirementVersionEvidence
from reqpilot.domain.requirements.entity import Requirement, RequirementVersion

# ------------------------------------------------------------------ #
# Identity
# ------------------------------------------------------------------ #

_PERSISTENCE_IDENTITY_SCHEMA = "requirement_persistence_identity_v1"


def _normalize_identity_text(value: str) -> str:
    """NFKC + strip + casefold——确定性 identity 文本规范化。"""
    return unicodedata.normalize("NFKC", value.strip()).casefold()


def _normalize_optional_identity_text(value: str | None) -> str:
    """None → ""，否则按 _normalize_identity_text 规范化。"""
    if value is None:
        return ""
    return _normalize_identity_text(value)


def _build_persistence_identity_payload(
    candidate: HandledRequirementCandidate,
) -> dict[str, object]:
    """构建持久化 identity JSON payload——不含 confidence、Evidence IDs、citation handles。"""
    return {
        "schema": _PERSISTENCE_IDENTITY_SCHEMA,
        "title": _normalize_identity_text(candidate.title),
        "requirement_type": candidate.requirement_type.value,
        "description": _normalize_optional_identity_text(candidate.description),
        "user_role": _normalize_optional_identity_text(candidate.user_role),
        "scenario": _normalize_optional_identity_text(candidate.scenario),
        "expected_behavior": _normalize_optional_identity_text(candidate.expected_behavior),
        "business_rules": sorted(_normalize_identity_text(br) for br in candidate.business_rules),
        "acceptance_criteria": sorted(
            _normalize_identity_text(ac) for ac in candidate.acceptance_criteria
        ),
        "risk_level": candidate.risk_level.value,
    }


def _make_origin_key(candidate: HandledRequirementCandidate) -> str:
    """从 HandledRequirementCandidate 生成 review-run-scoped origin_key。

    不含 confidence、不含 resolved_evidence_ids、不含 citation_handles。
    """
    payload = _build_persistence_identity_payload(candidate)
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return f"req:{digest}"


# ------------------------------------------------------------------ #
# Output
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class PersistedCandidateBinding:
    """规范持久化绑定——CandidateHandle → 数据库 Requirement/Version ID。"""

    candidate_handle: CandidateHandle
    requirement_id: UUID
    requirement_version_id: UUID
    created: bool


@dataclass(frozen=True, slots=True)
class PersistenceResult:
    """PersistRequirementCandidatesService 输出。

    bindings 顺序与 candidate_catalog.candidates 一致。
    created_count / reused_count 可从 bindings 推导。
    """

    bindings: tuple[PersistedCandidateBinding, ...]


# ------------------------------------------------------------------ #
# Service
# ------------------------------------------------------------------ #


class PersistRequirementCandidatesService:
    """持久化 Requirement + 初始 RequirementVersion + Evidence links。

    一个短写 UoW 内原子处理整个 candidate batch。
    不调用 ModelGateway、不修改 ReviewRun。
    """

    def __init__(self, *, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def execute(self, extraction_result: ExtractionResult) -> PersistenceResult:
        """向后兼容入口——不执行 token fence。"""
        return self._execute(extraction_result, processing_token=None)

    def execute_claimed(
        self,
        extraction_result: ExtractionResult,
        processing_token: UUID,
    ) -> PersistenceResult:
        """带执行租约 fencing 的持久化入口。

        fence 与 Requirement/Version/link 持久化共享同一 UoW 事务和行锁。
        fence 失败时不得写入任何 Requirement、Version 或 link。
        """
        return self._execute(extraction_result, processing_token=processing_token)

    # ------------------------------------------------------------------ #
    # 共享私有实现
    # ------------------------------------------------------------------ #

    def _execute(
        self,
        extraction_result: ExtractionResult,
        *,
        processing_token: UUID | None,
    ) -> PersistenceResult:
        catalog = extraction_result.candidate_catalog
        citation = extraction_result.citation_catalog
        canonical = extraction_result.canonical_evidence

        # ── 纯内存验证 ──
        self._validate_extraction_result(catalog, citation, canonical)

        # ── 空 candidates ──
        if not catalog.candidates:
            return PersistenceResult(bindings=())

        pid = catalog.project_id
        rid = catalog.review_run_id

        # ── 写 UoW ──
        with self._uow_factory() as uow:
            # ── 事务内 fence ──
            if processing_token is not None:
                uow.review_runs.fence_execution_lease(pid, rid, processing_token)

            # 数据库验证：ReviewRun
            run = uow.review_runs.get_by_id(pid, rid)
            if run is None:
                raise NotFoundError(f"ReviewRun {rid} 不存在（project={pid}）")

            # 数据库验证：Evidence
            db_evidence_list = uow.evidence.list_by_review_run(pid, rid)
            db_evidence_by_id: dict[UUID, Evidence] = {ev.id: ev for ev in db_evidence_list}
            self._validate_db_evidence(canonical, db_evidence_by_id, catalog)

            # 处理每个 candidate
            bindings: list[PersistedCandidateBinding] = []
            for candidate in catalog.candidates:
                binding = self._persist_one(uow, candidate, pid, rid)
                bindings.append(binding)

            uow.commit()

        return PersistenceResult(bindings=tuple(bindings))

    # ------------------------------------------------------------------ #
    # 纯内存验证
    # ------------------------------------------------------------------ #

    @staticmethod
    def _validate_extraction_result(
        catalog: RequirementCandidateCatalog,
        citation: CitationCatalog,
        canonical: tuple[Evidence, ...],
    ) -> None:
        # catalog ↔ citation project/run
        if catalog.project_id != citation.project_id:
            raise ValidationError(
                f"catalog.project_id ({catalog.project_id}) "
                f"与 citation.project_id ({citation.project_id}) 不一致"
            )
        if catalog.review_run_id != citation.review_run_id:
            raise ValidationError(
                f"catalog.review_run_id ({catalog.review_run_id}) "
                f"与 citation.review_run_id ({citation.review_run_id}) 不一致"
            )

        pid = catalog.project_id
        rid = catalog.review_run_id

        # canonical Evidence project/run
        canonical_ids: set[UUID] = set()
        for ev in canonical:
            if ev.project_id != pid:
                raise ValidationError(
                    f"canonical Evidence {ev.id} project_id={ev.project_id}, expected={pid}"
                )
            if ev.review_run_id != rid:
                raise ValidationError(
                    f"canonical Evidence {ev.id} review_run_id={ev.review_run_id}, expected={rid}"
                )
            if ev.id in canonical_ids:
                raise ValidationError(f"canonical Evidence ID 重复: {ev.id}")
            canonical_ids.add(ev.id)

        # CitationBinding set == canonical set
        binding_ids = {b.evidence_id for b in citation.bindings}
        if binding_ids != canonical_ids:
            raise ValidationError(
                "CitationCatalog binding Evidence 集合与 canonical_evidence 集合不一致"
            )

        # candidate citation resolution
        seen_handles: set[CandidateHandle] = set()
        for candidate in catalog.candidates:
            if candidate.handle in seen_handles:
                raise ValidationError(f"candidate handle 重复: {candidate.handle}")
            seen_handles.add(candidate.handle)

            if len(candidate.citation_handles) != len(candidate.resolved_evidence_ids):
                raise ValidationError(
                    f"citation_handles 与 resolved_evidence_ids 数量不一致 "
                    f"(candidate={candidate.handle})"
                )

            for ch, ev_id in zip(
                candidate.citation_handles, candidate.resolved_evidence_ids, strict=True
            ):
                binding = citation.resolve(ch)
                if binding.evidence_id != ev_id:
                    raise ValidationError(
                        f"CitationCatalog.resolve({ch})={binding.evidence_id} "
                        f"与 resolved_evidence_id={ev_id} 不一致"
                    )
                if ev_id not in canonical_ids:
                    raise ValidationError(
                        f"resolved Evidence ID {ev_id} 不在 canonical_evidence 中"
                    )

    # ------------------------------------------------------------------ #
    # 数据库 Evidence 验证
    # ------------------------------------------------------------------ #

    @staticmethod
    def _validate_db_evidence(
        canonical: tuple[Evidence, ...],
        db_by_id: dict[UUID, Evidence],
        catalog: RequirementCandidateCatalog,
    ) -> None:
        """验证 canonical Evidence 和 resolved Evidence 均存在于数据库且一致。"""
        pid = catalog.project_id
        rid = catalog.review_run_id

        for c_ev in canonical:
            db_ev = db_by_id.get(c_ev.id)
            if db_ev is None:
                raise ValidationError(f"Evidence {c_ev.id} 不在数据库 review_run={rid} 中")
            _assert_evidence_snapshot_equal(db_ev, c_ev)

            if db_ev.project_id != pid:
                raise ValidationError(
                    f"数据库 Evidence {db_ev.id} project_id={db_ev.project_id}, expected={pid}"
                )
            if db_ev.review_run_id != rid:
                raise ValidationError(
                    f"数据库 Evidence {db_ev.id} review_run_id={db_ev.review_run_id}, "
                    f"expected={rid}"
                )

        for candidate in catalog.candidates:
            for ev_id in candidate.resolved_evidence_ids:
                if ev_id not in db_by_id:
                    raise ValidationError(f"resolved Evidence {ev_id} 不在数据库中")
                db_ev = db_by_id[ev_id]
                if db_ev.project_id != pid:
                    raise ValidationError(f"resolved Evidence {ev_id} project 不匹配")
                if db_ev.review_run_id != rid:
                    raise ValidationError(f"resolved Evidence {ev_id} review_run 不匹配")

    # ------------------------------------------------------------------ #
    # 单个 candidate 持久化
    # ------------------------------------------------------------------ #

    def _persist_one(
        self,
        uow: UnitOfWork,
        candidate: HandledRequirementCandidate,
        pid: UUID,
        rid: UUID,
    ) -> PersistedCandidateBinding:
        origin_key = _make_origin_key(candidate)
        existing = uow.requirements.find_by_origin_key(pid, rid, origin_key)

        if existing is None:
            return self._create_new(uow, candidate, pid, rid, origin_key)
        else:
            return self._reuse_existing(uow, candidate, pid, rid, existing)

    def _create_new(
        self,
        uow: UnitOfWork,
        candidate: HandledRequirementCandidate,
        pid: UUID,
        rid: UUID,
        origin_key: str,
    ) -> PersistedCandidateBinding:
        req = Requirement(
            project_id=pid,
            origin_key=origin_key,
            created_by_review_run_id=rid,
        )
        rv = RequirementVersion(
            project_id=pid,
            requirement_id=req.id,
            version_number=1,
            title=candidate.title,
            requirement_type=candidate.requirement_type,
            review_run_id=rid,
            description=candidate.description,
            user_role=candidate.user_role,
            scenario=candidate.scenario,
            expected_behavior=candidate.expected_behavior,
            business_rules=candidate.business_rules,
            acceptance_criteria=candidate.acceptance_criteria,
            risk_level=candidate.risk_level,
            confidence=candidate.confidence,
        )
        persisted_req, persisted_rv = uow.requirements.create_with_initial_version(req, rv)

        # Evidence links
        links = [
            RequirementVersionEvidence(
                project_id=pid,
                requirement_version_id=persisted_rv.id,
                evidence_id=ev_id,
                relation=EvidenceRelation.SUPPORTS,
            )
            for ev_id in candidate.resolved_evidence_ids
        ]
        uow.evidence.link_to_requirement_version(pid, persisted_rv.id, links)

        return PersistedCandidateBinding(
            candidate_handle=candidate.handle,
            requirement_id=persisted_req.id,
            requirement_version_id=persisted_rv.id,
            created=True,
        )

    def _reuse_existing(
        self,
        uow: UnitOfWork,
        candidate: HandledRequirementCandidate,
        pid: UUID,
        rid: UUID,
        existing_req: Requirement,
    ) -> PersistedCandidateBinding:
        # version snapshot equality
        existing_rv = uow.requirements.get_current_version(pid, existing_req.id)
        if existing_rv is None:
            raise ConflictError(f"Requirement {existing_req.id} 缺少当前版本")
        if existing_rv.version_number != 1:
            raise ConflictError(
                f"Requirement {existing_req.id} version_number={existing_rv.version_number}, "
                "expected=1"
            )

        _assert_version_snapshot_equal(existing_rv, candidate, pid, rid, existing_req.id)

        # link set equality
        existing_links = uow.evidence.list_for_requirement_version(pid, existing_rv.id)
        expected_link_set = frozenset(
            (ev_id, EvidenceRelation.SUPPORTS) for ev_id in candidate.resolved_evidence_ids
        )
        db_link_set = frozenset((ev.id, rel) for ev, rel in existing_links)
        if expected_link_set != db_link_set:
            raise ConflictError(
                f"Evidence link set 不一致: requirement_version_id={existing_rv.id}"
            )

        return PersistedCandidateBinding(
            candidate_handle=candidate.handle,
            requirement_id=existing_req.id,
            requirement_version_id=existing_rv.id,
            created=False,
        )


# ------------------------------------------------------------------ #
# Snapshot equality helpers
# ------------------------------------------------------------------ #


def _assert_evidence_snapshot_equal(db_ev: Evidence, c_ev: Evidence) -> None:
    """比较数据库 Evidence 与传入 canonical Evidence 的全部 14 业务字段。"""
    diffs: list[str] = []

    def _chk(label: str, a: object, b: object) -> None:
        if a != b:
            diffs.append(label)

    _chk("id", db_ev.id, c_ev.id)
    _chk("project_id", db_ev.project_id, c_ev.project_id)
    _chk("review_run_id", db_ev.review_run_id, c_ev.review_run_id)
    _chk("document_id", db_ev.document_id, c_ev.document_id)
    _chk("document_version_id", db_ev.document_version_id, c_ev.document_version_id)
    _chk("chunk_id", db_ev.chunk_id, c_ev.chunk_id)
    _chk("chunk_index", db_ev.chunk_index, c_ev.chunk_index)
    _chk("text_snapshot", db_ev.text_snapshot, c_ev.text_snapshot)
    _chk("reference_snapshot", db_ev.reference_snapshot, c_ev.reference_snapshot)
    _chk("source_type", db_ev.source_type, c_ev.source_type)
    _chk("page_number", db_ev.page_number, c_ev.page_number)
    _chk("slide_number", db_ev.slide_number, c_ev.slide_number)
    _chk("sheet_name", db_ev.sheet_name, c_ev.sheet_name)
    _chk("cell_range", db_ev.cell_range, c_ev.cell_range)
    _chk("heading_path", tuple(db_ev.heading_path), tuple(c_ev.heading_path))

    if diffs:
        raise ConflictError(f"Evidence {c_ev.id} snapshot 不一致: fields={diffs}")


def _assert_version_snapshot_equal(
    db_rv: RequirementVersion,
    candidate: HandledRequirementCandidate,
    pid: UUID,
    rid: UUID,
    expected_requirement_id: UUID,
) -> None:
    """比较数据库 RequirementVersion 与 candidate 的完整快照（含 confidence）。"""
    diffs: list[str] = []

    def _chk(label: str, a: object, b: object) -> None:
        if a != b:
            diffs.append(label)

    _chk("project_id", db_rv.project_id, pid)
    _chk("requirement_id", db_rv.requirement_id, expected_requirement_id)
    _chk("version_number", db_rv.version_number, 1)
    _chk("review_run_id", db_rv.review_run_id, rid)
    _chk("title", db_rv.title, candidate.title)
    _chk("requirement_type", db_rv.requirement_type, candidate.requirement_type)
    _chk("description", db_rv.description, candidate.description)
    _chk("user_role", db_rv.user_role, candidate.user_role)
    _chk("scenario", db_rv.scenario, candidate.scenario)
    _chk("expected_behavior", db_rv.expected_behavior, candidate.expected_behavior)
    _chk("business_rules", db_rv.business_rules, candidate.business_rules)
    _chk("acceptance_criteria", db_rv.acceptance_criteria, candidate.acceptance_criteria)
    _chk("risk_level", db_rv.risk_level, candidate.risk_level)
    _chk("confidence", db_rv.confidence, candidate.confidence)

    if diffs:
        raise ConflictError(
            f"RequirementVersion snapshot 不一致: "
            f"requirement_id={db_rv.requirement_id}, fields={diffs}"
        )
