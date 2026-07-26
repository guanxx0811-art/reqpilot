"""SparseBackfillService 单元测试。"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest

from reqpilot.application.ingestion.models import Chunk, make_chunk_id
from reqpilot.application.retrieval.sparse_backfill_service import SparseBackfillService
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.enums import DocumentType, IndexStatus, ParseStatus, SourceKind
from reqpilot.domain.errors import NotFoundError, SparseEncodingError
from reqpilot.domain.retrieval import SparseVector


def _version(project_id: UUID) -> DocumentVersion:
    return DocumentVersion(
        project_id=project_id,
        document_id=uuid4(),
        document_type=DocumentType.PDF,
        source_kind=SourceKind.FILE,
        version_number=1,
        filename="test.pdf",
        parse_status=ParseStatus.READY,
        index_status=IndexStatus.READY,
    )


def _chunks(version_id: UUID, n: int) -> list[Chunk]:
    return [
        Chunk(
            id=make_chunk_id(version_id, i),
            project_id=uuid4(),
            document_id=uuid4(),
            document_version_id=version_id,
            chunk_index=i,
            text=f"chunk {i}",
            source_type="paragraph",
            char_count=len(f"chunk {i}"),
        )
        for i in range(n)
    ]


class _FakeVersionRepo:
    def __init__(self, version: DocumentVersion | None) -> None:
        self._version = version
        self.get_by_version_id_calls: list[UUID] = []

    def get_by_version_id(self, version_id: UUID) -> DocumentVersion | None:
        self.get_by_version_id_calls.append(version_id)
        return self._version


class _FakeChunkRepo:
    def __init__(self, chunks: list[Chunk]) -> None:
        self._chunks = list(chunks)
        self.list_by_version_calls: list[UUID] = []

    def list_by_version(self, document_version_id: UUID) -> list[Chunk]:
        self.list_by_version_calls.append(document_version_id)
        return list(self._chunks)


@dataclass
class _FakeUoW:
    version_repo: _FakeVersionRepo
    chunk_repo: _FakeChunkRepo
    committed: bool = False
    closed: bool = False

    @property
    def document_versions(self) -> _FakeVersionRepo:
        return self.version_repo

    @property
    def chunks(self) -> _FakeChunkRepo:
        return self.chunk_repo

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None: ...

    def __enter__(self) -> _FakeUoW:
        return self

    def __exit__(self, *args: object) -> None:
        self.closed = True


class _FakeSparseEncoder:
    def __init__(
        self,
        *,
        fail: bool = False,
        empty_for: set[int] | None = None,
        uow: _FakeUoW | None = None,
    ) -> None:
        self.fail = fail
        self.empty_for = empty_for or set()
        self._uow = uow
        self.encode_documents_calls: list[list[str]] = []

    def encode_documents(self, texts: list[str]) -> list[SparseVector]:
        if self._uow is not None and not self._uow.closed:
            raise AssertionError("encoder 被调用时 Session 尚未关闭")
        self.encode_documents_calls.append(list(texts))
        if self.fail:
            raise SparseEncodingError("fail")
        result = []
        for i, _t in enumerate(texts):
            if i in self.empty_for:
                result.append(SparseVector(indices=[], values=[]))
            else:
                result.append(SparseVector(indices=[1], values=[1.0]))
        return result

    def encode_query(self, text: str) -> SparseVector:
        return SparseVector(indices=[1], values=[1.0])


class _FakeSparseVectorWriter:
    def __init__(self, *, fail: bool = False, uow: _FakeUoW | None = None) -> None:
        self.fail = fail
        self._uow = uow
        self.calls: list[tuple[list[UUID], list[SparseVector]]] = []

    def upsert_sparse_vectors(self, chunk_ids: list[UUID], vectors: list[SparseVector]) -> None:
        if self._uow is not None and not self._uow.closed:
            raise AssertionError("writer 被调用时 Session 尚未关闭")
        self.calls.append((list(chunk_ids), list(vectors)))
        if self.fail:
            raise SparseEncodingError("write fail")


def _build(
    project_id: UUID,
    version: DocumentVersion | None = None,
    chunks: list[Chunk] | None = None,
    *,
    encoder_fail: bool = False,
    encoder_empty: set[int] | None = None,
    writer_fail: bool = False,
) -> tuple[SparseBackfillService, _FakeUoW, _FakeSparseEncoder, _FakeSparseVectorWriter]:
    vrepo = _FakeVersionRepo(version)
    crepo = _FakeChunkRepo(chunks or [])
    uow = _FakeUoW(vrepo, crepo)
    encoder = _FakeSparseEncoder(fail=encoder_fail, empty_for=encoder_empty, uow=uow)
    writer = _FakeSparseVectorWriter(fail=writer_fail, uow=uow)
    svc = SparseBackfillService(
        uow_factory=lambda: uow,
        sparse_encoder=encoder,
        sparse_vector_writer=writer,
    )
    return svc, uow, encoder, writer


# --- normal ---


def test_backfill_returns_chunk_count() -> None:
    pid = uuid4()
    vid = uuid4()
    version = _version(pid)
    version.id = vid
    chunks = _chunks(vid, 3)
    svc, uow, enc, writer = _build(pid, version, chunks)
    n = svc.backfill_version(pid, vid)
    assert n == 3
    assert len(writer.calls[0][0]) == 3


def test_backfill_encodes_all_chunks() -> None:
    pid = uuid4()
    vid = uuid4()
    version = _version(pid)
    version.id = vid
    chunks = _chunks(vid, 3)
    svc, uow, enc, writer = _build(pid, version, chunks)
    svc.backfill_version(pid, vid)
    assert enc.encode_documents_calls[0] == [c.text for c in chunks]


def test_backfill_passes_correct_chunk_ids() -> None:
    pid = uuid4()
    vid = uuid4()
    version = _version(pid)
    version.id = vid
    chunks = _chunks(vid, 2)
    svc, uow, enc, writer = _build(pid, version, chunks)
    svc.backfill_version(pid, vid)
    assert writer.calls[0][0] == [c.id for c in chunks]


# --- project isolation ---


def test_backfill_rejects_wrong_project() -> None:
    pid = uuid4()
    other_pid = uuid4()
    vid = uuid4()
    version = _version(pid)
    version.id = vid
    svc, uow, enc, writer = _build(other_pid, version)
    with pytest.raises(NotFoundError):
        svc.backfill_version(other_pid, vid)


def test_backfill_version_not_found() -> None:
    pid = uuid4()
    svc, uow, enc, writer = _build(pid, None)
    with pytest.raises(NotFoundError):
        svc.backfill_version(pid, uuid4())


# --- no chunks ---


def test_backfill_no_chunks_raises_not_found() -> None:
    pid = uuid4()
    vid = uuid4()
    version = _version(pid)
    version.id = vid
    svc, uow, enc, writer = _build(pid, version, [])
    with pytest.raises(NotFoundError):
        svc.backfill_version(pid, vid)
    assert enc.encode_documents_calls == []


# --- empty vector ---


def test_backfill_empty_vector_fails() -> None:
    pid = uuid4()
    vid = uuid4()
    version = _version(pid)
    version.id = vid
    chunks = _chunks(vid, 3)
    svc, uow, enc, writer = _build(pid, version, chunks, encoder_empty={1})
    with pytest.raises(SparseEncodingError):
        svc.backfill_version(pid, vid)
    # 不应写入任何数据
    assert writer.calls == []


# --- encoder failure ---


def test_backfill_encoder_failure_propagates() -> None:
    pid = uuid4()
    vid = uuid4()
    version = _version(pid)
    version.id = vid
    chunks = _chunks(vid, 2)
    svc, uow, enc, writer = _build(pid, version, chunks, encoder_fail=True)
    with pytest.raises(SparseEncodingError):
        svc.backfill_version(pid, vid)


# --- writer failure ---


def test_backfill_writer_failure_propagates() -> None:
    pid = uuid4()
    vid = uuid4()
    version = _version(pid)
    version.id = vid
    chunks = _chunks(vid, 2)
    svc, uow, enc, writer = _build(pid, version, chunks, writer_fail=True)
    with pytest.raises(SparseEncodingError):
        svc.backfill_version(pid, vid)


# --- idempotent ---


def test_backfill_idempotent() -> None:
    pid = uuid4()
    vid = uuid4()
    version = _version(pid)
    version.id = vid
    chunks = _chunks(vid, 2)
    svc, uow, enc, writer = _build(pid, version, chunks)
    n1 = svc.backfill_version(pid, vid)
    n2 = svc.backfill_version(pid, vid)
    assert n1 == 2
    assert n2 == 2
    assert len(writer.calls) == 2


# --- Session lifecycle ---


def test_backfill_session_closed_before_encoder() -> None:
    pid = uuid4()
    vid = uuid4()
    version = _version(pid)
    version.id = vid
    chunks = _chunks(vid, 2)
    svc, uow, enc, writer = _build(pid, version, chunks)
    svc.backfill_version(pid, vid)
    # Session 应在 encoder 调用前关闭
    assert uow.closed
    assert enc.encode_documents_calls


# --- no embedding / no PG modification ---


def test_backfill_does_not_modify_pg() -> None:
    pid = uuid4()
    vid = uuid4()
    version = _version(pid)
    version.id = vid
    chunks = _chunks(vid, 2)
    svc, uow, enc, writer = _build(pid, version, chunks)
    svc.backfill_version(pid, vid)
    # ParseStatus 和 IndexStatus 不应改变
    assert version.parse_status is ParseStatus.READY
    assert version.index_status is IndexStatus.READY
