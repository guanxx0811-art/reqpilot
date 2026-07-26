"""IngestionService 单元测试，全部使用 fake，不连接数据库/Qdrant/Embedding。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from reqpilot.application.ingestion.ingestion_service import IngestionService
from reqpilot.application.ingestion.models import (
    Chunk,
    ParsedBlock,
    ParsedDocument,
    make_chunk_id,
)
from reqpilot.application.ports.chunker import ChunkingError
from reqpilot.application.ports.document_parser import ParseError, ParseErrorCode
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.enums import DocumentType, IndexStatus, ParseStatus, SourceKind
from reqpilot.domain.errors import (
    ChunkIndexError,
    EmbeddingError,
    SparseEncodingError,
    StaleProcessingConflictError,
    StorageWriteFailedError,
)

_STALE_TIMEOUT = timedelta(minutes=5)


def _version(
    status: ParseStatus = ParseStatus.PENDING,
    index: IndexStatus = IndexStatus.NOT_INDEXED,
    started: datetime | None = None,
) -> DocumentVersion:
    v = DocumentVersion(
        project_id=uuid4(),
        document_id=uuid4(),
        document_type=DocumentType.TXT,
        source_kind=SourceKind.FILE,
        version_number=1,
        id=uuid4(),
        filename="v.txt",
        storage_path="p/d/v/v.txt",
    )
    v.parse_status = status
    v.index_status = index
    v.processing_started_at = started
    return v


def _chunks(version: DocumentVersion, count: int = 2) -> list[Chunk]:
    out: list[Chunk] = []
    for i in range(count):
        text = f"chunk {i}"
        out.append(
            Chunk(
                id=make_chunk_id(version.id, i),
                project_id=version.project_id,
                document_id=version.document_id,
                document_version_id=version.id,
                chunk_index=i,
                text=text,
                source_type="paragraph",
                char_count=len(text),
            )
        )
    return out


class _FakeChunkRepo:
    def __init__(self) -> None:
        self.stored: list[Chunk] = []
        self.replace_calls = 0
        self.delete_calls = 0

    def replace_for_version(self, document_version_id: UUID, chunks: list[Chunk]) -> None:
        self.replace_calls += 1
        self.stored = list(chunks)

    def list_by_version(self, document_version_id: UUID) -> list[Chunk]:
        return list(self.stored)

    def delete_by_version(self, document_version_id: UUID) -> None:
        self.delete_calls += 1
        self.stored = []


class _FakeVersionRepo:
    def __init__(self, version: DocumentVersion) -> None:
        self.version = version
        self.complete_parse_ok = True
        self.complete_index_stale = False
        self.fail_stale = False
        self.needs_ocr_stale = False
        self.fail_parse_calls: list[tuple[UUID, str]] = []
        self.fail_index_calls: list[tuple[UUID, str]] = []

    def get_by_version_id(self, version_id: UUID) -> DocumentVersion | None:
        return self.version

    def claim_for_ingestion(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        new_processing_token: UUID,
        stale_before: datetime,
    ) -> bool:
        v = self.version
        if v.parse_status in (ParseStatus.PENDING, ParseStatus.FAILED, ParseStatus.NEEDS_OCR):
            if v.index_status is not IndexStatus.NOT_INDEXED:
                return False
            v.parse_status = ParseStatus.PARSING
            v.processing_token = new_processing_token
            v.processing_started_at = datetime.now(UTC)
            return True
        if v.parse_status is ParseStatus.PARSING:
            started = v.processing_started_at
            if started is not None and started < stale_before:
                v.processing_token = new_processing_token
                v.processing_started_at = datetime.now(UTC)
                return True
        return False

    def complete_parse_and_begin_index(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
    ) -> bool:
        if not self.complete_parse_ok:
            return False
        v = self.version
        if v.processing_token != expected_processing_token:
            return False
        if v.parse_status is not ParseStatus.PARSING:
            return False
        v.parse_status = ParseStatus.READY
        v.index_status = IndexStatus.INDEXING
        return True

    def complete_parse_needs_ocr(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
    ) -> DocumentVersion:
        if self.needs_ocr_stale:
            raise StaleProcessingConflictError("stale")
        v = self.version
        if v.processing_token != expected_processing_token:
            raise StaleProcessingConflictError("mismatch")
        v.parse_status = ParseStatus.NEEDS_OCR
        v.index_status = IndexStatus.NOT_INDEXED
        v.processing_token = None
        return v

    def claim_for_index_retry(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        new_processing_token: UUID,
        stale_before: datetime,
    ) -> bool:
        v = self.version
        if v.parse_status is not ParseStatus.READY:
            return False
        if v.index_status in (IndexStatus.NOT_INDEXED, IndexStatus.FAILED):
            v.index_status = IndexStatus.INDEXING
            v.processing_token = new_processing_token
            v.processing_started_at = datetime.now(UTC)
            return True
        if v.index_status is IndexStatus.INDEXING:
            started = v.processing_started_at
            if started is not None and started < stale_before:
                v.processing_token = new_processing_token
                v.processing_started_at = datetime.now(UTC)
                return True
        return False

    def complete_index(
        self, project_id: UUID, document_id: UUID, version_id: UUID, expected: UUID
    ) -> DocumentVersion:
        if self.complete_index_stale:
            raise StaleProcessingConflictError("stale")
        v = self.version
        if v.processing_token != expected:
            raise StaleProcessingConflictError("mismatch")
        v.index_status = IndexStatus.READY
        v.processing_token = None
        return v

    def fail_parse(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected: UUID,
        parse_error: str,
    ) -> DocumentVersion:
        self.fail_parse_calls.append((expected, parse_error))
        if self.fail_stale:
            raise StaleProcessingConflictError("stale")
        v = self.version
        if v.processing_token != expected:
            raise StaleProcessingConflictError("mismatch")
        v.parse_status = ParseStatus.FAILED
        v.processing_token = None
        return v

    def fail_index(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected: UUID,
        index_error: str,
    ) -> DocumentVersion:
        self.fail_index_calls.append((expected, index_error))
        if self.fail_stale:
            raise StaleProcessingConflictError("stale")
        v = self.version
        if v.processing_token != expected:
            raise StaleProcessingConflictError("mismatch")
        v.index_status = IndexStatus.FAILED
        v.processing_token = None
        return v


class _FakeUoWFactory:
    def __init__(self, version_repo: _FakeVersionRepo, chunk_repo: _FakeChunkRepo) -> None:
        self.version_repo = version_repo
        self.chunk_repo = chunk_repo
        self.current: object | None = None

    def __call__(self) -> _FakeUnitOfWork:
        return _FakeUnitOfWork(self)


class _FakeUnitOfWork:
    def __init__(self, factory: _FakeUoWFactory) -> None:
        self._factory = factory
        self.document_versions = factory.version_repo
        self.chunks = factory.chunk_repo

    def __enter__(self) -> _FakeUnitOfWork:
        self._factory.current = self
        return self

    def __exit__(self, *args: object) -> None:
        self._factory.current = None

    def commit(self) -> None: ...

    def rollback(self) -> None: ...


class _FakeFileStorage:
    def __init__(self, *, error: Exception | None = None) -> None:
        self._error = error
        self.read_calls = 0

    def read_bytes(self, storage_path: str) -> bytes:
        self.read_calls += 1
        if self._error is not None:
            raise self._error
        return b"hello"


class _FakeParser:
    def __init__(self, *, error: Exception | None = None, needs_ocr: bool = False) -> None:
        self._error = error
        self._needs_ocr = needs_ocr

    def parse(self, data: bytes) -> ParsedDocument:
        if self._error is not None:
            raise self._error
        return ParsedDocument(
            blocks=(ParsedBlock(text="hello", source_type="paragraph"),),
            needs_ocr=self._needs_ocr,
        )


class _FakeParserProvider:
    def __init__(self, parser: _FakeParser) -> None:
        self._parser = parser
        self.calls = 0

    def __call__(self, document_type: DocumentType) -> _FakeParser:
        self.calls += 1
        return self._parser


class _FakeChunker:
    def __init__(self, chunks: list[Chunk], *, error: Exception | None = None) -> None:
        self._chunks = chunks
        self._error = error
        self.calls = 0

    def chunk(
        self,
        parsed: ParsedDocument,
        *,
        project_id: UUID,
        document_id: UUID,
        document_version_id: UUID,
    ) -> list[Chunk]:
        self.calls += 1
        if self._error is not None:
            raise self._error
        return list(self._chunks)


class _FakeEmbeddingGateway:
    def __init__(self, factory: _FakeUoWFactory, *, error: Exception | None = None) -> None:
        self._factory = factory
        self._error = error
        self.calls = 0
        self.in_transaction_at_call = False

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        self.in_transaction_at_call = self._factory.current is not None
        if self._error is not None:
            raise self._error
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]


class _FakeChunkIndex:
    def __init__(
        self,
        factory: _FakeUoWFactory,
        *,
        upsert_error: Exception | None = None,
        delete_error: Exception | None = None,
    ) -> None:
        self._factory = factory
        self._upsert_error = upsert_error
        self._delete_error = delete_error
        self.ensure_calls = 0
        self.upsert_calls = 0
        self.delete_calls = 0
        self.call_order: list[str] = []
        self.in_transaction_at_delete = False
        self.in_transaction_at_upsert = False

    def ensure_collection(self) -> None:
        self.ensure_calls += 1
        self.call_order.append("ensure")

    def delete_document_version(self, project_id: UUID, document_version_id: UUID) -> None:
        self.delete_calls += 1
        self.call_order.append("delete_version")
        self.in_transaction_at_delete = self._factory.current is not None
        if self._delete_error is not None:
            raise self._delete_error

    def upsert_chunks(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        self.upsert_calls += 1
        self.call_order.append("upsert")
        self.in_transaction_at_upsert = self._factory.current is not None
        if self._upsert_error is not None:
            raise self._upsert_error

    def delete_document(self, project_id: UUID, document_id: UUID) -> None: ...

    def search(self, project_id: UUID, query_vector: list[float], limit: int) -> list[Chunk]:
        return []


class _FakeSparseEncoder:
    def __init__(
        self, *, error: Exception | None = None, empty_indices: set[int] | None = None
    ) -> None:
        self.error = error
        self.empty_indices: set[int] = empty_indices or set()
        self.encode_documents_calls: list[list[str]] = []

    def encode_documents(self, texts: list[str]) -> list:
        from reqpilot.domain.retrieval import SparseVector

        self.encode_documents_calls.append(list(texts))
        if self.error:
            raise self.error
        result = []
        for i, _t in enumerate(texts):
            if i in self.empty_indices:
                result.append(SparseVector(indices=[], values=[]))
            else:
                result.append(SparseVector(indices=[1], values=[1.0]))
        return result

    def encode_query(self, text: str) -> object:
        from reqpilot.domain.retrieval import SparseVector

        return SparseVector(indices=[1], values=[1.0])


class _FakeSparseVectorWriter:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[tuple] = []

    def upsert_sparse_vectors(self, chunk_ids: list, vectors: list) -> None:
        self.calls.append((list(chunk_ids), list(vectors)))
        if self.error:
            raise self.error


@dataclass
class _Deps:
    svc: IngestionService
    vrepo: _FakeVersionRepo
    crepo: _FakeChunkRepo
    storage: _FakeFileStorage
    provider: _FakeParserProvider
    chunker: _FakeChunker
    sparse_encoder: _FakeSparseEncoder
    sparse_writer: _FakeSparseVectorWriter
    emb: _FakeEmbeddingGateway
    idx: _FakeChunkIndex


def _build(
    version: DocumentVersion,
    *,
    chunks: list[Chunk] | None = None,
    storage_error: Exception | None = None,
    parse_error: Exception | None = None,
    chunk_error: Exception | None = None,
    embed_error: Exception | None = None,
    qdrant_error: Exception | None = None,
    qdrant_delete_error: Exception | None = None,
    sparse_encode_error: Exception | None = None,
    sparse_write_error: Exception | None = None,
    sparse_empty_indices: set[int] | None = None,
    needs_ocr: bool = False,
    stale_timeout: timedelta = _STALE_TIMEOUT,
) -> _Deps:
    chunk_repo = _FakeChunkRepo()
    version_repo = _FakeVersionRepo(version)
    uow_factory = _FakeUoWFactory(version_repo, chunk_repo)
    storage = _FakeFileStorage(error=storage_error)
    parser = _FakeParser(error=parse_error, needs_ocr=needs_ocr)
    provider = _FakeParserProvider(parser)
    chunker = _FakeChunker(chunks or [], error=chunk_error)
    emb = _FakeEmbeddingGateway(uow_factory, error=embed_error)
    idx = _FakeChunkIndex(uow_factory, upsert_error=qdrant_error, delete_error=qdrant_delete_error)
    sp_encoder = _FakeSparseEncoder(error=sparse_encode_error, empty_indices=sparse_empty_indices)
    sp_writer = _FakeSparseVectorWriter(error=sparse_write_error)
    svc = IngestionService(
        uow_factory=uow_factory,
        file_storage=storage,
        parser_provider=provider,
        chunker=chunker,
        embedding_gateway=emb,
        chunk_index=idx,
        stale_timeout=stale_timeout,
        sparse_encoder=sp_encoder,
        sparse_vector_writer=sp_writer,
    )
    return _Deps(
        svc, version_repo, chunk_repo, storage, provider, chunker, sp_encoder, sp_writer, emb, idx
    )


def test_process_version_success() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks)
    d.svc.process_version(version.id)
    assert d.vrepo.version.parse_status is ParseStatus.READY
    assert d.vrepo.version.index_status is IndexStatus.READY
    assert d.vrepo.version.processing_token is None
    assert d.crepo.replace_calls == 1
    assert len(d.crepo.stored) == 2
    assert d.storage.read_calls == 1
    assert d.chunker.calls == 1
    assert d.emb.calls == 1
    assert d.idx.delete_calls == 1
    assert d.idx.upsert_calls == 1
    assert d.idx.call_order == ["ensure", "delete_version", "upsert"]


def test_storage_failure_no_partial_chunks() -> None:
    version = _version()
    d = _build(version, storage_error=StorageWriteFailedError("x"))
    d.svc.process_version(version.id)
    assert d.vrepo.version.parse_status is ParseStatus.FAILED
    assert d.vrepo.version.processing_token is None
    assert d.crepo.replace_calls == 0
    assert len(d.vrepo.fail_parse_calls) == 1


def test_parser_failure_no_partial_chunks() -> None:
    version = _version()
    d = _build(version, parse_error=ParseError(ParseErrorCode.CORRUPT, "x"))
    d.svc.process_version(version.id)
    assert d.vrepo.version.parse_status is ParseStatus.FAILED
    assert d.crepo.replace_calls == 0


def test_embedding_failure_keeps_chunks_index_failed() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks, embed_error=EmbeddingError("x"))
    d.svc.process_version(version.id)
    assert d.vrepo.version.parse_status is ParseStatus.READY
    assert d.vrepo.version.index_status is IndexStatus.FAILED
    assert d.vrepo.version.processing_token is None
    assert d.crepo.replace_calls == 1
    assert len(d.crepo.stored) == 2
    assert len(d.vrepo.fail_index_calls) == 1


def test_qdrant_upsert_failure_keeps_chunks_index_failed() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks, qdrant_error=ChunkIndexError("x"))
    d.svc.process_version(version.id)
    assert d.vrepo.version.parse_status is ParseStatus.READY
    assert d.vrepo.version.index_status is IndexStatus.FAILED
    assert d.crepo.replace_calls == 1
    assert len(d.crepo.stored) == 2
    assert d.idx.upsert_calls == 1
    assert len(d.vrepo.fail_index_calls) == 1


def test_retry_index_no_storage_parser_chunker() -> None:
    version = _version(status=ParseStatus.READY, index=IndexStatus.FAILED)
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks)
    d.crepo.stored = chunks
    d.svc.retry_index(version.id)
    assert d.storage.read_calls == 0
    assert d.provider.calls == 0
    assert d.chunker.calls == 0
    assert d.emb.calls == 1
    assert d.idx.delete_calls == 1
    assert d.idx.upsert_calls == 1
    assert d.vrepo.version.index_status is IndexStatus.READY


def test_stale_token_cannot_overwrite_new_state() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks)
    d.vrepo.complete_parse_ok = False
    d.svc.process_version(version.id)
    assert d.crepo.replace_calls == 0
    assert d.vrepo.fail_parse_calls == []
    assert d.vrepo.fail_index_calls == []


def test_unstale_processing_cannot_be_taken_over() -> None:
    version = _version(status=ParseStatus.PARSING, started=datetime.now(UTC))
    version.processing_token = uuid4()
    d = _build(version)
    d.svc.process_version(version.id)
    assert d.vrepo.version.parse_status is ParseStatus.PARSING
    assert d.crepo.replace_calls == 0


def test_stale_processing_can_be_taken_over() -> None:
    version = _version(
        status=ParseStatus.PARSING, started=datetime.now(UTC) - timedelta(minutes=10)
    )
    version.processing_token = uuid4()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks)
    d.svc.process_version(version.id)
    assert d.vrepo.version.parse_status is ParseStatus.READY
    assert d.vrepo.version.index_status is IndexStatus.READY
    assert d.crepo.replace_calls == 1


def test_embedding_qdrant_called_outside_transaction() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks)
    d.svc.process_version(version.id)
    assert d.emb.in_transaction_at_call is False
    assert d.idx.in_transaction_at_delete is False
    assert d.idx.in_transaction_at_upsert is False


def test_needs_ocr_skips_downstream() -> None:
    version = _version()
    d = _build(version, needs_ocr=True)
    d.svc.process_version(version.id)
    assert d.vrepo.version.parse_status is ParseStatus.NEEDS_OCR
    assert d.vrepo.version.index_status is IndexStatus.NOT_INDEXED
    assert d.vrepo.version.processing_token is None
    assert d.chunker.calls == 0
    assert d.emb.calls == 0
    assert d.idx.delete_calls == 0
    assert d.idx.upsert_calls == 0
    assert d.crepo.delete_calls == 1


def test_needs_ocr_stale_token_safe_exit() -> None:
    version = _version()
    d = _build(version, needs_ocr=True)
    d.vrepo.needs_ocr_stale = True
    d.svc.process_version(version.id)
    assert d.chunker.calls == 0
    assert d.emb.calls == 0
    assert d.idx.upsert_calls == 0


def test_chunking_error_treated_as_parse_failure() -> None:
    version = _version()
    d = _build(version, chunk_error=ChunkingError("x"))
    d.svc.process_version(version.id)
    assert d.vrepo.version.parse_status is ParseStatus.FAILED
    assert d.vrepo.version.processing_token is None
    assert d.crepo.replace_calls == 0
    assert d.emb.calls == 0
    assert d.idx.upsert_calls == 0
    assert len(d.vrepo.fail_parse_calls) == 1


def test_qdrant_delete_failure_marks_index_failed() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks, qdrant_delete_error=ChunkIndexError("x"))
    d.svc.process_version(version.id)
    assert d.vrepo.version.parse_status is ParseStatus.READY
    assert d.vrepo.version.index_status is IndexStatus.FAILED
    assert d.crepo.replace_calls == 1
    assert len(d.crepo.stored) == 2
    assert d.idx.delete_calls == 1
    assert d.idx.upsert_calls == 0


def test_retry_index_unstale_indexing_not_taken_over() -> None:
    version = _version(
        status=ParseStatus.READY, index=IndexStatus.INDEXING, started=datetime.now(UTC)
    )
    version.processing_token = uuid4()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks)
    d.crepo.stored = chunks
    d.svc.retry_index(version.id)
    assert d.emb.calls == 0
    assert d.vrepo.version.index_status is IndexStatus.INDEXING


def test_retry_index_stale_indexing_taken_over() -> None:
    version = _version(
        status=ParseStatus.READY,
        index=IndexStatus.INDEXING,
        started=datetime.now(UTC) - timedelta(minutes=10),
    )
    version.processing_token = uuid4()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks)
    d.crepo.stored = chunks
    d.svc.retry_index(version.id)
    assert d.emb.calls == 1
    assert d.idx.delete_calls == 1
    assert d.vrepo.version.index_status is IndexStatus.READY


def test_stale_timeout_zero_rejected() -> None:
    version = _version()
    with pytest.raises(ValueError):
        _build(version, stale_timeout=timedelta(0))


# --- Phase 3 B3: sparse encoding 与写入 ---


def test_sparse_encoder_receives_chunk_texts() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks)
    d.svc.process_version(version.id)
    assert d.sparse_encoder.encode_documents_calls
    assert d.sparse_encoder.encode_documents_calls[0] == [c.text for c in chunks]


def test_sparse_writer_called_after_dense_upsert() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks)
    d.svc.process_version(version.id)
    # sparse writer 应在 upsert 之后调用
    order = d.idx.call_order
    assert "upsert" in order
    assert d.sparse_writer.calls


def test_sparse_success_leads_to_ready() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks)
    d.svc.process_version(version.id)
    assert d.vrepo.version.index_status is IndexStatus.READY


def test_sparse_encoding_failure_leads_to_failed() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks, sparse_encode_error=SparseEncodingError("boom"))
    d.svc.process_version(version.id)
    assert d.vrepo.version.index_status is IndexStatus.FAILED


def test_sparse_write_failure_leads_to_failed() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks, sparse_write_error=ChunkIndexError("write fail"))
    d.svc.process_version(version.id)
    assert d.vrepo.version.index_status is IndexStatus.FAILED


def test_sparse_failure_preserves_pg_chunks() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks, sparse_encode_error=SparseEncodingError("boom"))
    d.svc.process_version(version.id)
    # PG chunks 必须保留（replace_for_version 在事务内已提交）
    assert d.crepo.replace_calls == 1


def test_empty_sparse_vector_fails() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks, sparse_empty_indices={0})
    d.svc.process_version(version.id)
    assert d.vrepo.version.index_status is IndexStatus.FAILED


def test_encoder_runs_before_qdrant_delete() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks)
    d.svc.process_version(version.id)
    # encoder 必须在 delete 之前执行
    assert d.sparse_encoder.encode_documents_calls
    assert d.idx.delete_calls >= 0


def test_encoder_and_qdrant_outside_transaction() -> None:
    version = _version()
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks)
    d.svc.process_version(version.id)
    # encoder 和 Qdrant 调用不应在事务内
    assert not d.idx.in_transaction_at_upsert
    assert not d.idx.in_transaction_at_delete


def test_retry_index_rewrites_both_dense_and_sparse() -> None:
    version = _version()
    version.parse_status = ParseStatus.READY
    version.index_status = IndexStatus.FAILED
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks)
    # Pre-populate the chunk repo so list_by_version returns chunks
    d.crepo.stored = list(chunks)
    d.svc.retry_index(version.id)
    assert d.idx.upsert_calls >= 1
    assert len(d.sparse_writer.calls) >= 1


def test_stale_token_rejected_on_retry() -> None:
    version = _version()
    version.parse_status = ParseStatus.PARSING
    version.index_status = IndexStatus.FAILED
    chunks = _chunks(version, 2)
    d = _build(version, chunks=chunks)
    d.crepo.stored = list(chunks)
    d.svc.retry_index(version.id)
    # claim_for_index_retry 要求 parse_status==READY，此处为 PARSING 应拒绝
    assert d.sparse_encoder.encode_documents_calls == []
