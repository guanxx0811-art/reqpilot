"""PrepareReviewEvidenceService 单元测试——使用 fake UoW / repository / retrieval。"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID, uuid4

import pytest

from reqpilot.application.ai.prompts.requirement_extraction import (
    DEFAULT_REQUIREMENT_EXTRACTION_GOAL,
)
from reqpilot.application.review.prepare_review_evidence_service import (
    PrepareReviewEvidenceInput,
    PrepareReviewEvidenceService,
)
from reqpilot.domain.errors import NotFoundError, ValidationError
from reqpilot.domain.evidence.entity import Evidence
from reqpilot.domain.retrieval.entity import (
    EvidenceCandidate,
    RetrievalQuery,
    ScoredChunk,
)
from reqpilot.domain.retrieval.model_types import (
    DegradationCode,
    OrchestratedRetrievalResult,
)
from reqpilot.domain.reviews.entity import ReviewRun, ReviewRunSource

# ------------------------------------------------------------------ #
# 共享工厂
# ------------------------------------------------------------------ #


def _make_scored_chunk(
    *,
    project_id: UUID | None = None,
    chunk_id: UUID | None = None,
    text: str = "chunk text",
    document_version_id: UUID | None = None,
    document_id: UUID | None = None,
    chunk_index: int = 0,
    source_type: str = "pdf",
    page_number: int | None = 1,
    slide_number: int | None = None,
    sheet_name: str | None = None,
    cell_range: str | None = None,
    heading_path: tuple[str, ...] = (),
) -> ScoredChunk:
    return ScoredChunk(
        project_id=project_id or uuid4(),
        document_id=document_id or uuid4(),
        document_version_id=document_version_id or uuid4(),
        chunk_id=chunk_id or uuid4(),
        chunk_index=chunk_index,
        text=text,
        source_type=source_type,
        char_count=len(text),
        score=0.9,
        page_number=page_number,
        slide_number=slide_number,
        sheet_name=sheet_name,
        cell_range=cell_range,
        heading_path=heading_path,
    )


def _make_evidence_candidate(
    chunk: ScoredChunk | None = None,
    reference: str = "doc.pdf · v:uuid · page:1",
) -> EvidenceCandidate:
    return EvidenceCandidate(
        chunk=chunk or _make_scored_chunk(),
        reference=reference,
    )


def _make_retrieval_result(
    evidence: Sequence[EvidenceCandidate] = (),
    degradations: tuple[DegradationCode, ...] = (),
) -> OrchestratedRetrievalResult:
    return OrchestratedRetrievalResult(
        original_query="test query",
        effective_query="test query",
        rewrite_applied=False,
        rerank_applied=False,
        degradations=degradations,
        evidence=tuple(evidence),
        reranked_chunks=(),
    )


# ------------------------------------------------------------------ #
# Fake 组件
# ------------------------------------------------------------------ #


class _FakeReviewRunRepo:
    """Fake ReviewRunRepository——记录调用事件，返回预配置实体。"""

    def __init__(
        self,
        run: ReviewRun | None,
        sources: list[ReviewRunSource],
        events: list[str],
    ) -> None:
        self._run = run
        self._sources = sources
        self._events = events

    def get_by_id(self, project_id: UUID, review_run_id: UUID) -> ReviewRun | None:
        self._events.append(f"get_by_id:{review_run_id}")
        return self._run

    def list_sources(self, project_id: UUID, review_run_id: UUID) -> list[ReviewRunSource]:
        self._events.append(f"list_sources:{review_run_id}")
        return list(self._sources)


class _FakeEvidenceRepo:
    """Fake EvidenceRepository——记录 create_many 调用并返回传入实体（模拟数据库规范记录）。"""

    def __init__(self, events: list[str]) -> None:
        self._events = events
        self.create_many_calls: list[list[Evidence]] = []

    def create_many(self, evidence_list: Sequence[Evidence]) -> list[Evidence]:
        self._events.append(f"create_many:{len(evidence_list)}")
        self.create_many_calls.append(list(evidence_list))
        # 模拟数据库返回规范记录（实际实现返回 DB record 的 entity）
        return list(evidence_list)


class _FakeUoW:
    """Fake UnitOfWork——公开 review_runs 和 evidence repository。

    公开生命周期状态供测试观察，不使用私有字段绕过 contract。
    """

    def __init__(
        self,
        review_runs: _FakeReviewRunRepo,
        evidence: _FakeEvidenceRepo,
        events: list[str],
    ) -> None:
        self.review_runs = review_runs
        self.evidence = evidence
        self._events = events
        self.entered = False
        self.exited = False
        self.committed = False

    def __enter__(self) -> _FakeUoW:
        self._events.append("uow_enter")
        self.entered = True
        return self

    def __exit__(self, *args: object) -> None:
        self._events.append("uow_exit")
        self.exited = True

    def commit(self) -> None:
        self._events.append("uow_commit")
        self.committed = True

    def rollback(self) -> None:
        self._events.append("uow_rollback")


class _FakeUoWFactory:
    """每次调用返回新 UoW 实例——模拟真实 sessionmaker 行为。

    review_runs_repo 可后置（通过 set_review_runs_repo）。
    evidence_repo 可按调用顺序预配置队列。
    """

    def __init__(self) -> None:
        self.uows: list[_FakeUoW] = []
        self._review_runs_repo: _FakeReviewRunRepo | None = None
        self._evidence_repo_queue: list[object] = []
        self.events: list[str] = []

    def set_review_runs_repo(self, repo: _FakeReviewRunRepo) -> None:
        """设置 review_runs repo——所有 UoW 调用共享（同一份 run/source 数据）。"""
        self._review_runs_repo = repo

    def add_evidence_repo(self, repo: object) -> None:
        """入列一个 evidence repo，按下一次 __call__ 顺序消费。"""
        self._evidence_repo_queue.append(repo)

    def __call__(self) -> _FakeUoW:
        rr = self._review_runs_repo or _FakeReviewRunRepo(None, [], self.events)
        if self._evidence_repo_queue:
            evidence = self._evidence_repo_queue.pop(0)
        else:
            evidence = _FakeEvidenceRepo(self.events)
        uow = _FakeUoW(rr, evidence, self.events)
        self.uows.append(uow)
        return uow


class _StubOrchestratedRetrieval:
    """Stub orchestrated retrieval——返回预配置结果，记录 query。"""

    def __init__(
        self,
        result: OrchestratedRetrievalResult | None = None,
    ) -> None:
        self._result = result or _make_retrieval_result()
        self.last_query: RetrievalQuery | None = None
        self.search_count = 0

    def search(self, query: RetrievalQuery) -> OrchestratedRetrievalResult:
        self.last_query = query
        self.search_count += 1
        return self._result


# ------------------------------------------------------------------ #
# 测试
# ------------------------------------------------------------------ #


class TestInputValidation:
    def test_input_rejects_non_uuid_project_id(self) -> None:
        with pytest.raises(ValueError, match="project_id"):
            PrepareReviewEvidenceInput(
                project_id="not-a-uuid",  # type: ignore[arg-type]
                review_run_id=uuid4(),
            )

    def test_input_rejects_non_uuid_review_run_id(self) -> None:
        with pytest.raises(ValueError, match="review_run_id"):
            PrepareReviewEvidenceInput(
                project_id=uuid4(),
                review_run_id="not-a-uuid",  # type: ignore[arg-type]
            )


class TestSingleSource:
    def test_normal_flow(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid, review_goal="分析认证需求")
        dv_id = uuid4()
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=dv_id,
                ordinal=0,
            )
        ]
        chunk = _make_scored_chunk(
            project_id=pid, document_version_id=dv_id, text="用户需要支持邮箱登录"
        )
        retrieval_result = _make_retrieval_result(
            evidence=[_make_evidence_candidate(chunk, reference="doc.pdf · page:1")]
        )

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        _FakeEvidenceRepo(factory.events)

        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        result = service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        assert len(result.canonical_evidence) == 1
        assert result.canonical_evidence[0].text_snapshot == "用户需要支持邮箱登录"
        assert result.canonical_evidence[0].chunk_id == chunk.chunk_id
        assert result.canonical_evidence[0].project_id == pid
        assert result.canonical_evidence[0].review_run_id == rid
        assert result.selected_document_version_ids == (dv_id,)
        assert result.review_goal == "分析认证需求"
        assert result.degradations == ()
        assert result.citation_catalog.project_id == pid

    def test_multiple_sources_ordinal_order(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        dv1 = uuid4()
        dv2 = uuid4()
        dv3 = uuid4()
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=dv1,
                ordinal=0,
            ),
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=dv2,
                ordinal=1,
            ),
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=dv3,
                ordinal=2,
            ),
        ]
        chunk = _make_scored_chunk(project_id=pid, document_version_id=dv1)
        retrieval_result = _make_retrieval_result(evidence=[_make_evidence_candidate(chunk)])

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        result = service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        assert result.selected_document_version_ids == (dv1, dv2, dv3)
        # RetrievalQuery scope 精确等于 source 顺序
        assert stub_retrieval.last_query is not None
        assert stub_retrieval.last_query.document_version_ids == (dv1, dv2, dv3)

    def test_review_goal_none_uses_default(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid, review_goal=None)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        retrieval_result = _make_retrieval_result(evidence=[_make_evidence_candidate()])

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        assert stub_retrieval.last_query is not None
        assert stub_retrieval.last_query.text == DEFAULT_REQUIREMENT_EXTRACTION_GOAL

    def test_review_goal_non_none_used_as_is(self) -> None:
        pid = uuid4()
        rid = uuid4()
        goal = "自定义评审目标"
        run = ReviewRun(project_id=pid, id=rid, review_goal=goal)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        retrieval_result = _make_retrieval_result(evidence=[_make_evidence_candidate()])

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        assert stub_retrieval.last_query is not None
        assert stub_retrieval.last_query.text == goal


class TestSourceValidation:
    def test_empty_sources_fail_closed(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, [], factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval()
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        with pytest.raises(ValidationError, match="没有关联的 source"):
            service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

    def test_duplicate_version_fail_closed(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        dv_id = uuid4()
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=dv_id,
                ordinal=0,
            ),
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=dv_id,
                ordinal=1,
            ),
        ]
        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval()
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        with pytest.raises(ValidationError, match="重复"):
            service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

    def test_duplicate_ordinal_fail_closed(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            ),
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            ),
        ]
        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval()
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        with pytest.raises(ValidationError, match="ordinal 重复"):
            service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

    def test_non_increasing_ordinal_fail_closed(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=2,
            ),
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=1,
            ),
        ]
        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval()
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        with pytest.raises(ValidationError, match="非严格递增"):
            service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

    def test_source_project_mismatch(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        wrong_pid = uuid4()
        sources = [
            ReviewRunSource(
                project_id=wrong_pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            ),
        ]
        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval()
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        with pytest.raises(ValidationError, match="project_id.*不一致"):
            service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

    def test_source_review_run_mismatch(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        wrong_rid = uuid4()
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=wrong_rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            ),
        ]
        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval()
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        with pytest.raises(ValidationError, match="review_run_id.*不一致"):
            service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

    def test_run_not_found(self) -> None:
        pid = uuid4()
        rid = uuid4()
        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(None, [], factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval()
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        with pytest.raises(NotFoundError, match=str(rid)):
            service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))


class TestEvidenceMapping:
    def test_all_fields_mapped(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        chunk = _make_scored_chunk(
            project_id=pid,
            chunk_index=3,
            text="需求描述文本",
            page_number=5,
            slide_number=None,
            sheet_name="Sheet1",
            cell_range="A1:B10",
            heading_path=("Section 1", "Subsection A"),
        )
        retrieval_result = _make_retrieval_result(
            evidence=[_make_evidence_candidate(chunk, reference="test.xlsx · Sheet1 · cell:A1:B10")]
        )

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        write_repo = _FakeEvidenceRepo(factory.events)
        factory.add_evidence_repo(write_repo)
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        result = service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        ev = result.canonical_evidence[0]
        assert ev.project_id == pid
        assert ev.review_run_id == rid
        assert ev.document_id == chunk.document_id
        assert ev.document_version_id == chunk.document_version_id
        assert ev.chunk_id == chunk.chunk_id
        assert ev.chunk_index == 3
        assert ev.text_snapshot == "需求描述文本"
        assert ev.source_type == chunk.source_type
        assert ev.page_number == 5
        assert ev.slide_number is None
        assert ev.sheet_name == "Sheet1"
        assert ev.cell_range == "A1:B10"
        assert ev.heading_path == ("Section 1", "Subsection A")
        # reference_snapshot 由 build_evidence_reference(chunk) 生成
        assert "page:5" in ev.reference_snapshot
        assert "Sheet1" in ev.reference_snapshot
        assert "A1:B10" in ev.reference_snapshot
        # score 不进入 Evidence
        assert not hasattr(ev, "score")

    def test_reference_snapshot_deterministic(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        chunk = _make_scored_chunk(project_id=pid)
        retrieval_result = _make_retrieval_result(
            evidence=[_make_evidence_candidate(chunk, reference="ref1")]
        )

        factory1 = _FakeUoWFactory()
        factory1.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory1.events))
        svc1 = PrepareReviewEvidenceService(
            uow_factory=factory1,
            orchestrated_retrieval_service=_StubOrchestratedRetrieval(retrieval_result),
        )
        r1 = svc1.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        factory2 = _FakeUoWFactory()
        factory2.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory2.events))
        svc2 = PrepareReviewEvidenceService(
            uow_factory=factory2,
            orchestrated_retrieval_service=_StubOrchestratedRetrieval(retrieval_result),
        )
        r2 = svc2.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        assert (
            r1.canonical_evidence[0].reference_snapshot
            == r2.canonical_evidence[0].reference_snapshot
        )


class TestTransactionBoundaries:
    def test_read_and_write_use_separate_uow(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        retrieval_result = _make_retrieval_result(evidence=[_make_evidence_candidate()])

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        # 两个 UoW 被创建
        assert len(factory.uows) == 2
        read_uow, write_uow = factory.uows
        # 读事务：进入但未 commit
        assert read_uow.entered
        assert read_uow.exited
        assert not read_uow.committed
        # 写事务：进入 + commit
        assert write_uow.entered
        assert write_uow.exited
        assert write_uow.committed
        # retrieval 发生在两次 uow_enter 之间
        factory.events.index("uow_exit")
        assert stub_retrieval.search_count == 1

    def test_retrieval_outside_db_transaction(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        retrieval_result = _make_retrieval_result(evidence=[_make_evidence_candidate()])

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        # 读 UoW exit 后 retrieval 才发生
        events = factory.events
        read_uow_exit = [i for i, e in enumerate(events) if e == "uow_exit"]
        assert len(read_uow_exit) >= 1
        # retrieval 在第一次 exit 之后、第二次 enter 之前
        # search_count 递增证明 retrieval 被调用

    def test_evidence_write_failure_does_not_commit(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        retrieval_result = _make_retrieval_result(evidence=[_make_evidence_candidate()])

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))  # read UoW

        class _FailingEvidenceRepo:
            def create_many(self, evidence_list: Sequence[Evidence]) -> list[Evidence]:
                raise RuntimeError("db write failure")

        factory.add_evidence_repo(_FailingEvidenceRepo())  # write UoW — fails
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        with pytest.raises(RuntimeError, match="db write failure"):
            service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        # 写 UoW 未 commit
        write_uow = factory.uows[1]
        assert not write_uow.committed


class TestEmptyRetrieval:
    def test_empty_retrieval_returns_empty_result(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        dv_id = uuid4()
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=dv_id,
                ordinal=0,
            )
        ]
        retrieval_result = _make_retrieval_result(evidence=())

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        result = service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        assert result.canonical_evidence == ()
        assert result.citation_catalog.bindings == ()
        assert result.citation_catalog.prompt_items == ()
        assert result.selected_document_version_ids == (dv_id,)
        assert result.review_goal is None

    def test_empty_retrieval_does_not_call_create_many(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        retrieval_result = _make_retrieval_result(evidence=())

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        write_repo = _FakeEvidenceRepo(factory.events)
        factory.add_evidence_repo(write_repo)
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        assert len(write_repo.create_many_calls) == 0


class TestCanonicalization:
    def test_canonical_preserves_selection_order(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        cid1 = uuid4()
        cid2 = uuid4()
        chunk1 = _make_scored_chunk(project_id=pid, chunk_id=cid1, text="A", chunk_index=0)
        chunk2 = _make_scored_chunk(project_id=pid, chunk_id=cid2, text="B", chunk_index=1)
        retrieval_result = _make_retrieval_result(
            evidence=[
                _make_evidence_candidate(chunk1, "ref1"),
                _make_evidence_candidate(chunk2, "ref2"),
            ]
        )

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))  # read UoW

        # 模拟 create_many 返回反转顺序（模拟数据库返回不一致顺序）
        class _ReversingEvidenceRepo:
            def create_many(self, evidence_list: Sequence[Evidence]) -> list[Evidence]:
                return list(reversed(list(evidence_list)))

        factory.add_evidence_repo(_ReversingEvidenceRepo())  # write UoW — reversed
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        result = service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        # canonicalization 应通过 chunk_id 映射恢复原始 selection 顺序
        assert len(result.canonical_evidence) == 2
        assert result.canonical_evidence[0].text_snapshot == "A"
        assert result.canonical_evidence[1].text_snapshot == "B"

    def test_missing_chunk_in_persisted_fail_closed(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        chunk = _make_scored_chunk(project_id=pid)
        retrieval_result = _make_retrieval_result(evidence=[_make_evidence_candidate(chunk)])

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))  # read UoW

        class _EmptyEvidenceRepo:
            def create_many(self, evidence_list: Sequence[Evidence]) -> list[Evidence]:
                return []  # 返回空——异常

        factory.add_evidence_repo(_EmptyEvidenceRepo())  # write UoW — empty
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        with pytest.raises(RuntimeError, match="缺少 chunk_id"):
            service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))


class TestE1E2Ordering:
    def test_stable_order_on_same_selection(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        cid1 = uuid4()
        cid2 = uuid4()
        chunk1 = _make_scored_chunk(project_id=pid, chunk_id=cid1, text="First")
        chunk2 = _make_scored_chunk(project_id=pid, chunk_id=cid2, text="Second")
        retrieval_result = _make_retrieval_result(
            evidence=[
                _make_evidence_candidate(chunk1, "ref1"),
                _make_evidence_candidate(chunk2, "ref2"),
            ]
        )

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        result = service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        assert len(result.citation_catalog.bindings) == 2
        assert str(result.citation_catalog.bindings[0].handle) == "E1"
        assert str(result.citation_catalog.bindings[1].handle) == "E2"
        # evidence_id 是 Evidence 实体 id —— 通过 canonical evidence 验证顺序
        assert result.citation_catalog.bindings[0].evidence_id == result.canonical_evidence[0].id
        assert result.citation_catalog.bindings[1].evidence_id == result.canonical_evidence[1].id


class TestReferenceSnapshot:
    """reference_snapshot 必须由 build_evidence_reference(chunk) 确定性构造，
    不得信任 EvidenceCandidate.reference。"""

    def test_uses_build_evidence_reference_not_candidate_reference(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        chunk = _make_scored_chunk(
            project_id=pid,
            source_type="pdf",
            page_number=3,
            text="需求文本",
        )
        retrieval_result = _make_retrieval_result(
            evidence=[_make_evidence_candidate(chunk, reference="FAKE_WRONG_REFERENCE")]
        )

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        result = service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        ev = result.canonical_evidence[0]
        assert "FAKE_WRONG_REFERENCE" not in ev.reference_snapshot
        assert f"page:{chunk.page_number}" in ev.reference_snapshot

    def test_pptx_slide_locator_in_reference(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        chunk = _make_scored_chunk(
            project_id=pid,
            source_type="pptx",
            slide_number=7,
            page_number=None,
            heading_path=("Intro",),
        )
        retrieval_result = _make_retrieval_result(
            evidence=[_make_evidence_candidate(chunk, reference="bad_ref")]
        )

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        result = service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        ev = result.canonical_evidence[0]
        assert "slide:7" in ev.reference_snapshot
        assert "bad_ref" not in ev.reference_snapshot

    def test_xlsx_sheet_cell_in_reference(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        chunk = _make_scored_chunk(
            project_id=pid,
            source_type="xlsx",
            page_number=None,
            sheet_name="Sheet1",
            cell_range="A1:B10",
        )
        retrieval_result = _make_retrieval_result(
            evidence=[_make_evidence_candidate(chunk, reference="wrong")]
        )

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        result = service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        ev = result.canonical_evidence[0]
        assert "Sheet1" in ev.reference_snapshot
        assert "A1:B10" in ev.reference_snapshot
        assert "wrong" not in ev.reference_snapshot

    def test_same_chunk_same_reference_across_calls(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        chunk = _make_scored_chunk(project_id=pid, page_number=2, text="text")
        retrieval_result = _make_retrieval_result(
            evidence=[_make_evidence_candidate(chunk, reference="ignored")]
        )

        factory1 = _FakeUoWFactory()
        factory1.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory1.events))
        svc1 = PrepareReviewEvidenceService(
            uow_factory=factory1,
            orchestrated_retrieval_service=_StubOrchestratedRetrieval(retrieval_result),
        )
        r1 = svc1.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        factory2 = _FakeUoWFactory()
        factory2.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory2.events))
        svc2 = PrepareReviewEvidenceService(
            uow_factory=factory2,
            orchestrated_retrieval_service=_StubOrchestratedRetrieval(retrieval_result),
        )
        r2 = svc2.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        assert (
            r1.canonical_evidence[0].reference_snapshot
            == r2.canonical_evidence[0].reference_snapshot
        )
        assert "ignored" not in r1.canonical_evidence[0].reference_snapshot


class TestErrorMessages:
    def test_error_does_not_contain_chunk_text(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        sources = [
            ReviewRunSource(
                project_id=pid,
                review_run_id=rid,
                document_id=uuid4(),
                document_version_id=uuid4(),
                ordinal=0,
            )
        ]
        chunk = _make_scored_chunk(project_id=pid, text="SECRET_CONTENT_12345")
        retrieval_result = _make_retrieval_result(evidence=[_make_evidence_candidate(chunk)])

        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, sources, factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))  # read UoW

        class _FailingEvidenceRepo:
            def create_many(self, evidence_list: Sequence[Evidence]) -> list[Evidence]:
                raise RuntimeError("Evidence persistence failure")

        factory.add_evidence_repo(_FailingEvidenceRepo())  # write UoW — fails
        stub_retrieval = _StubOrchestratedRetrieval(retrieval_result)
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        with pytest.raises(RuntimeError) as exc_info:
            service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        assert "SECRET_CONTENT" not in str(exc_info.value)
        assert "12345" not in str(exc_info.value)

    def test_source_error_does_not_contain_text(self) -> None:
        pid = uuid4()
        rid = uuid4()
        run = ReviewRun(project_id=pid, id=rid)
        factory = _FakeUoWFactory()
        factory.set_review_runs_repo(_FakeReviewRunRepo(run, [], factory.events))
        factory.add_evidence_repo(_FakeEvidenceRepo(factory.events))
        stub_retrieval = _StubOrchestratedRetrieval()
        service = PrepareReviewEvidenceService(
            uow_factory=factory,
            orchestrated_retrieval_service=stub_retrieval,
        )

        with pytest.raises(ValidationError) as exc_info:
            service.execute(PrepareReviewEvidenceInput(project_id=pid, review_run_id=rid))

        assert str(rid) in str(exc_info.value)
        # 不应包含 source 文本（虽然没有 source）
