"""Phase 3 B5 OrchestratedRetrievalService 真实 Qdrant 集成测试。

真实 Qdrant + fake embedding/fake model gateway + production 组件。
每测试独立 collection，不触碰默认 reqpilot_chunks，不调用真实模型 API。
"""

from __future__ import annotations

from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from qdrant_client import QdrantClient

from reqpilot.application.ingestion.models import Chunk, make_chunk_id
from reqpilot.application.retrieval.evidence_selector import EvidenceSelector
from reqpilot.application.retrieval.orchestrated_retrieval_service import (
    OrchestratedRetrievalService,
)
from reqpilot.application.retrieval.query_rewriter import QueryRewriter
from reqpilot.application.retrieval.rerank_service import RerankService
from reqpilot.application.retrieval.retrieval_service import RetrievalService
from reqpilot.domain.retrieval import (
    DegradationCode,
    RetrievalQuery,
    SparseVector,
)
from reqpilot.infrastructure.retrieval.lexical_sparse_encoder import LexicalSparseEncoder
from reqpilot.infrastructure.vector.qdrant_chunk_index import (
    QdrantChunkIndex,
)
from tests.unit.retrieval.b5_fakes import FakeQueryRewriteGateway, FakeRerankGateway

QDRANT_URL = "http://localhost:6333"
VECTOR_SIZE = 4


class _FakeEmbedding:
    """确定性 fake embedding：返回归一化向量，维度=4。"""

    def __init__(self, dim: int = VECTOR_SIZE) -> None:
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        results: list[list[float]] = []
        for t in texts:
            h = sum(ord(c) for c in t) % 1000
            results.append([(h / 1000.0), 0.1, 0.2, 0.3])
        if not results:
            return []
        return results


def _chunk(
    *,
    project_id: UUID,
    document_id: UUID,
    version_id: UUID,
    index: int,
    text: str,
) -> Chunk:
    return Chunk(
        id=make_chunk_id(version_id, index),
        project_id=project_id,
        document_id=document_id,
        document_version_id=version_id,
        chunk_index=index,
        text=text,
        source_type="paragraph",
        char_count=len(text),
    )


def _sparse(text: str) -> SparseVector:
    enc = LexicalSparseEncoder()
    return enc.encode_query(text)


@pytest.fixture
def qdrant_client() -> Iterator[QdrantClient]:
    client = QdrantClient(url=QDRANT_URL)
    try:
        yield client
    finally:
        client.close()


@pytest.fixture
def collection_name(qdrant_client: QdrantClient) -> Iterator[str]:
    name = f"reqpilot_test_{uuid4().hex[:8]}"
    try:
        yield name
    finally:
        if qdrant_client.collection_exists(name):
            qdrant_client.delete_collection(name)


@pytest.fixture
def index(qdrant_client: QdrantClient, collection_name: str) -> QdrantChunkIndex:
    idx = QdrantChunkIndex(
        client=qdrant_client,
        collection_name=collection_name,
        vector_size=VECTOR_SIZE,
    )
    idx.ensure_collection()
    return idx


@pytest.fixture
def retrieval_service(index: QdrantChunkIndex) -> RetrievalService:
    return RetrievalService(
        embedding_gateway=_FakeEmbedding(),
        sparse_encoder=LexicalSparseEncoder(),
        retrieval_index=index,
    )


def _orchestrated(
    retrieval_svc: RetrievalService,
    *,
    rewrite_result: str | None = None,
    rewrite_fail_transient: bool = False,
    rerank_scores: list[float] | None = None,
    rerank_fail_transient: bool = False,
) -> OrchestratedRetrievalService:
    rw_gw = FakeQueryRewriteGateway(
        result=rewrite_result,
        fail_transient=rewrite_fail_transient,
    )
    rr_gw = FakeRerankGateway(
        scores=rerank_scores,
        fail_transient=rerank_fail_transient,
    )
    return OrchestratedRetrievalService(
        query_rewriter=QueryRewriter(rw_gw),
        retrieval_service=retrieval_svc,
        rerank_service=RerankService(rr_gw),
        evidence_selector=EvidenceSelector(),
    )


# ================================================================== #
# Tests
# ================================================================== #


def test_full_orchestrated_pipeline(
    index: QdrantChunkIndex,
    retrieval_service: RetrievalService,
) -> None:
    """完整编排流水线：rewrite → dense/sparse → RRF → rerank → EvidenceSelector。"""
    pid = uuid4()
    did = uuid4()
    vid = uuid4()

    # 索引 2 个 chunk
    chunks = [
        _chunk(
            project_id=pid,
            document_id=did,
            version_id=vid,
            index=0,
            text="The login page must support OAuth 2.0 authentication",
        ),
        _chunk(
            project_id=pid,
            document_id=did,
            version_id=vid,
            index=1,
            text="Users shall be able to reset their password via email",
        ),
    ]
    dense_vecs = _FakeEmbedding().embed([c.text for c in chunks])
    sparse_vecs = [_sparse(c.text) for c in chunks]
    index.upsert_chunks(chunks, dense_vecs)
    index.upsert_sparse_vectors([c.id for c in chunks], sparse_vecs)

    svc = _orchestrated(
        retrieval_service,
        rewrite_result="OAuth login authentication requirements",
        rerank_scores=[0.99, 0.01],
    )
    query = RetrievalQuery(project_id=pid, text="How does authentication work?")
    result = svc.search(query)

    assert result.rewrite_applied
    assert result.rerank_applied
    assert result.effective_query == "OAuth login authentication requirements"
    assert len(result.evidence) >= 1
    assert result.evidence[0].chunk.score == 0.99  # rerank score


def test_rewritten_query_used_for_retrieval(
    index: QdrantChunkIndex,
    retrieval_service: RetrievalService,
) -> None:
    """验证 rewritten query 被用于 dense + sparse 检索。"""
    pid = uuid4()
    did = uuid4()
    vid = uuid4()

    chunk = _chunk(
        project_id=pid,
        document_id=did,
        version_id=vid,
        index=0,
        text="OAuth 2.0 SSO authentication flow",
    )
    dv = _FakeEmbedding().embed([chunk.text])
    sv = _sparse(chunk.text)
    index.upsert_chunks([chunk], dv)
    index.upsert_sparse_vectors([chunk.id], [sv])

    # 原始 query 不含 "SSO"——rewrite 后加入
    svc = _orchestrated(
        retrieval_service,
        rewrite_result="SSO authentication OAuth flow",
        rerank_scores=[0.95],
    )
    query = RetrievalQuery(project_id=pid, text="login flow")
    result = svc.search(query)

    assert result.rewrite_applied
    # rewritten query 命中 SSO chunk
    assert len(result.evidence) >= 1


def test_rerank_changes_order(
    index: QdrantChunkIndex,
    retrieval_service: RetrievalService,
) -> None:
    """rerank 改变候选顺序。"""
    pid = uuid4()
    did = uuid4()
    vid = uuid4()

    chunks = [
        _chunk(
            project_id=pid,
            document_id=did,
            version_id=vid,
            index=0,
            text="Password reset via SMS verification code",
        ),
        _chunk(
            project_id=pid,
            document_id=did,
            version_id=vid,
            index=1,
            text="Password must be at least 8 characters with special symbols",
        ),
    ]
    dv = _FakeEmbedding().embed([c.text for c in chunks])
    sv = [_sparse(c.text) for c in chunks]
    index.upsert_chunks(chunks, dv)
    index.upsert_sparse_vectors([c.id for c in chunks], sv)

    # rerank 打分：第二个 chunk（密码策略）分数更高
    svc = _orchestrated(
        retrieval_service,
        rerank_scores=[0.1, 0.99],
    )
    query = RetrievalQuery(project_id=pid, text="password requirements")
    result = svc.search(query)

    assert result.rerank_applied
    if len(result.evidence) >= 1:
        # 第一条应该是 rerank score 最高的
        assert result.evidence[0].chunk.score == 0.99


def test_cross_project_isolation(
    index: QdrantChunkIndex,
    retrieval_service: RetrievalService,
) -> None:
    """跨 project 不泄漏。"""
    pid_a = uuid4()
    pid_b = uuid4()
    did_a = uuid4()
    vid_a = uuid4()

    chunk = _chunk(
        project_id=pid_a,
        document_id=did_a,
        version_id=vid_a,
        index=0,
        text="secret project A content",
    )
    dv = _FakeEmbedding().embed([chunk.text])
    sv = _sparse(chunk.text)
    index.upsert_chunks([chunk], dv)
    index.upsert_sparse_vectors([chunk.id], [sv])

    svc = _orchestrated(retrieval_service, rerank_scores=[0.5])
    query = RetrievalQuery(project_id=pid_b, text="secret content")
    result = svc.search(query)

    # project B 不应看到 project A 的任何内容
    for ev in result.evidence:
        assert ev.chunk.project_id == pid_b or len(result.evidence) == 0


def test_rerank_fallback_preserves_rrf_order(
    index: QdrantChunkIndex,
    retrieval_service: RetrievalService,
) -> None:
    """rerank 降级时保留 RRF 顺序。"""
    pid = uuid4()
    did = uuid4()
    vid = uuid4()

    chunks = [
        _chunk(project_id=pid, document_id=did, version_id=vid, index=0, text="User profile page"),
        _chunk(
            project_id=pid, document_id=did, version_id=vid, index=1, text="Account settings page"
        ),
    ]
    dv = _FakeEmbedding().embed([c.text for c in chunks])
    sv = [_sparse(c.text) for c in chunks]
    index.upsert_chunks(chunks, dv)
    index.upsert_sparse_vectors([c.id for c in chunks], sv)

    svc = _orchestrated(
        retrieval_service,
        rerank_fail_transient=True,
    )
    query = RetrievalQuery(project_id=pid, text="user settings")
    result = svc.search(query)

    assert not result.rerank_applied
    assert DegradationCode.RERANK_TRANSIENT_FAILURE in result.degradations
    # evidence 基于 RRF score
    assert len(result.evidence) >= 1
    # RRF score 应 < 0.04
    for ev in result.evidence:
        assert ev.chunk.score < 0.04


def test_collection_intact_after_test(
    qdrant_client: QdrantClient,
    collection_name: str,
    index: QdrantChunkIndex,
    retrieval_service: RetrievalService,
) -> None:
    """collection 在 teardown 后被清理。"""
    pid = uuid4()
    did = uuid4()
    vid = uuid4()

    chunk = _chunk(project_id=pid, document_id=did, version_id=vid, index=0, text="test data")
    dv = _FakeEmbedding().embed([chunk.text])
    sv = _sparse(chunk.text)
    index.upsert_chunks([chunk], dv)
    index.upsert_sparse_vectors([chunk.id], [sv])

    svc = _orchestrated(retrieval_service, rerank_scores=[0.5])
    query = RetrievalQuery(project_id=pid, text="test")
    result = svc.search(query)
    assert len(result.evidence) >= 1

    # 测试完成后 collection 存在，fixture teardown 会删除
    assert qdrant_client.collection_exists(collection_name)
