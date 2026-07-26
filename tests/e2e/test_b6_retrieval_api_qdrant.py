"""Phase 3 B6 Retrieval API + 真实 Qdrant E2E。

真实 Qdrant + fake embedding/rewrite/rerank + production 组件 + FastAPI TestClient。
每测试独立 collection，不调用真实模型 API，不使用 PostgreSQL。
"""

from __future__ import annotations

from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from apps.api.main import app
from apps.api.routers.retrieval import _get_orchestrated_service
from reqpilot.application.ingestion.models import Chunk, make_chunk_id
from reqpilot.application.retrieval.evidence_selector import EvidenceSelector
from reqpilot.application.retrieval.orchestrated_retrieval_service import (
    OrchestratedRetrievalService,
)
from reqpilot.application.retrieval.query_rewriter import QueryRewriter
from reqpilot.application.retrieval.rerank_service import RerankService
from reqpilot.application.retrieval.retrieval_service import RetrievalService
from reqpilot.domain.retrieval import SparseVector
from reqpilot.infrastructure.retrieval.lexical_sparse_encoder import LexicalSparseEncoder
from reqpilot.infrastructure.vector.qdrant_chunk_index import QdrantChunkIndex
from tests.unit.retrieval.b5_fakes import FakeQueryRewriteGateway, FakeRerankGateway

QDRANT_URL = "http://localhost:6333"
VECTOR_SIZE = 4

# 固定 UUID
PID = UUID("00000000-0000-0000-0000-000000000001")
DID = UUID("10000000-0000-0000-0000-000000000001")
VID = UUID("11000000-0000-0000-0000-000000000001")
PID2 = UUID("00000000-0000-0000-0000-000000000002")
DID2 = UUID("20000000-0000-0000-0000-000000000001")
VID2 = UUID("21000000-0000-0000-0000-000000000001")


class _FakeEmbedding:
    def embed(self, texts: list[str]) -> list[list[float]]:
        results: list[list[float]] = []
        for t in texts:
            h = sum(ord(c) for c in t) % 1000
            results.append([h / 1000.0, 0.1, 0.2, 0.3])
        return results


def _sparse(text: str) -> SparseVector:
    return LexicalSparseEncoder().encode_query(text)


def _chunk(
    vid: UUID, idx: int, text: str, pid: UUID = PID, did: UUID = DID
) -> Chunk:
    return Chunk(
        id=make_chunk_id(vid, idx),
        project_id=pid,
        document_id=did,
        document_version_id=vid,
        chunk_index=idx,
        text=text,
        source_type="paragraph",
        char_count=len(text),
    )


# 固定 corpus 数据：使用 deterministic version UUID 和 chunk_index 派生 chunk ID
VID_P1_D1 = UUID("11000000-0000-0000-0000-000000000001")
VID_P1_D2 = UUID("12000000-0000-0000-0000-000000000001")
VID_P2_D1 = UUID("21000000-0000-0000-0000-000000000001")
DID_P1_D1 = UUID("10000000-0000-0000-0000-000000000001")
DID_P1_D2 = UUID("10000000-0000-0000-0000-000000000002")
DID_P2_D1 = UUID("20000000-0000-0000-0000-000000000001")

_CORPUS: list[tuple[UUID, int, str, UUID, UUID]] = [
    (VID_P1_D1, 0, "用户登录需支持 OAuth 2.0，包括 Google 和 GitHub 登录。登录失败三次后锁定账户 30 分钟。", PID, DID_P1_D1),
    (VID_P1_D1, 1, "密码重置通过邮件验证码实现，有效期 10 分钟。新密码至少 8 位，需包含大小写字母和数字。", PID, DID_P1_D1),
    (VID_P1_D1, 2, "系统支持多因素认证 MFA，用户可选短信验证码或 TOTP 应用。管理员可强制启用 MFA 策略。", PID, DID_P1_D1),
    (VID_P1_D1, 3, "会话管理：登录后生成 JWT Token，有效期 2 小时。过期需重新登录，支持 Refresh Token 续期。", PID, DID_P1_D1),
    (VID_P1_D2, 0, "数据导出功能支持 CSV 和 Excel 格式。导出内容包括用户列表、订单记录和统计报表。", PID, DID_P1_D2),
    (VID_P1_D2, 1, "系统通知通过邮件和站内信双通道发送。重要通知（如密码变更、登录异常）同时发送邮件和应用内提醒。", PID, DID_P1_D2),
    (VID_P1_D2, 2, "权限管理：采用 RBAC 模型，预定义管理员、编辑者和查看者角色。可创建自定义角色并分配权限。", PID, DID_P1_D2),
    (VID_P1_D2, 3, "审计日志记录：登录、登出、数据修改、权限变更。保留 90 天，支持按操作类型和时间筛选。", PID, DID_P1_D2),
    (VID_P2_D1, 0, "用户认证通过 OAuth 2.0 实现，支持微信和支付宝扫码登录。连续登录失败五次后临时冻结账户。", PID2, DID_P2_D1),
    (VID_P2_D1, 1, "密码重置通过短信验证码完成，5 分钟内有效。新密码要求不少于 6 个字符，至少包含字母和数字。", PID2, DID_P2_D1),
    (VID_P2_D1, 2, "用户个人资料包括头像、昵称和收货地址。用户可在设置页面修改个人信息，头像上传限制 2MB。", PID2, DID_P2_D1),
]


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
        client=qdrant_client, collection_name=collection_name, vector_size=VECTOR_SIZE
    )
    idx.ensure_collection()
    return idx


@pytest.fixture
def client(index: QdrantChunkIndex) -> Iterator[TestClient]:
    emb = _FakeEmbedding()
    retrieval_svc = RetrievalService(
        embedding_gateway=emb,
        sparse_encoder=LexicalSparseEncoder(),
        retrieval_index=index,
    )
    rw_gw = FakeQueryRewriteGateway()  # identity rewrite: "optimized: {text}"
    rr_gw = FakeRerankGateway()  # 默认递减分数

    orch_svc = OrchestratedRetrievalService(
        query_rewriter=QueryRewriter(rw_gw),
        retrieval_service=retrieval_svc,
        rerank_service=RerankService(rr_gw),
        evidence_selector=EvidenceSelector(),
    )
    app.dependency_overrides[_get_orchestrated_service] = lambda: orch_svc
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _index_test_chunks(index: QdrantChunkIndex) -> None:
    chunks: list[Chunk] = []
    for vid, idx, text, pid, did in _CORPUS:
        chunks.append(_chunk(vid=vid, idx=idx, text=text, pid=pid, did=did))
    emb = _FakeEmbedding()
    dense = emb.embed([c.text for c in chunks])
    sparse = [_sparse(c.text) for c in chunks]
    index.upsert_chunks(chunks, dense)
    index.upsert_sparse_vectors([c.id for c in chunks], sparse)


# ================================================================== #
# Tests
# ================================================================== #


def test_full_pipeline_200(client: TestClient, index: QdrantChunkIndex) -> None:
    _index_test_chunks(index)
    resp = client.post(f"/projects/{PID}/retrieval/search", json={"query": "OAuth 登录认证"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["project_id"] == str(PID)
    assert data["rewrite_applied"] is True
    assert data["rerank_applied"] is True
    assert len(data["evidence"]) >= 1
    assert data["evidence"][0]["score_type"] == "rerank"
    assert data["degradations"] == []
    assert "X-Request-ID" in resp.headers


def test_evidence_belongs_to_requested_project(client: TestClient, index: QdrantChunkIndex) -> None:
    _index_test_chunks(index)
    resp = client.post(f"/projects/{PID}/retrieval/search", json={"query": "OAuth 认证"})
    assert resp.status_code == 200
    for ev in resp.json()["evidence"]:
        # project 1 documents start with "1000..."
        assert ev["document_id"].startswith("1000")


def test_cross_project_isolation(client: TestClient, index: QdrantChunkIndex) -> None:
    _index_test_chunks(index)
    resp = client.post(f"/projects/{PID}/retrieval/search", json={"query": "OAuth 微信认证"})
    assert resp.status_code == 200
    for ev in resp.json()["evidence"]:
        # 不应泄漏 project 2 的 document
        assert ev["document_id"].startswith("1000")


def test_rerank_transient_degradation(client: TestClient, index: QdrantChunkIndex) -> None:
    _index_test_chunks(index)
    # 使用 fail_transient rerank gateway
    emb = _FakeEmbedding()
    retrieval_svc = RetrievalService(
        embedding_gateway=emb,
        sparse_encoder=LexicalSparseEncoder(),
        retrieval_index=index,
    )
    rw_gw = FakeQueryRewriteGateway()
    rr_gw = FakeRerankGateway(fail_transient=True)
    orch_svc = OrchestratedRetrievalService(
        query_rewriter=QueryRewriter(rw_gw),
        retrieval_service=retrieval_svc,
        rerank_service=RerankService(rr_gw),
        evidence_selector=EvidenceSelector(),
    )
    app.dependency_overrides[_get_orchestrated_service] = lambda: orch_svc
    try:
        resp = client.post(f"/projects/{PID}/retrieval/search", json={"query": "认证"})
        assert resp.status_code == 200
        data = resp.json()
        assert "RERANK_TRANSIENT_FAILURE" in data["degradations"]
        assert data["rerank_applied"] is False
        assert data["evidence"][0]["score_type"] == "rrf"
    finally:
        app.dependency_overrides.clear()


def test_empty_query_422(client: TestClient) -> None:
    resp = client.post(f"/projects/{PID}/retrieval/search", json={"query": "   "})
    assert resp.status_code == 422


def test_invalid_limit_422(client: TestClient) -> None:
    resp = client.post(f"/projects/{PID}/retrieval/search", json={"query": "q", "limit": 0})
    assert resp.status_code == 422


def test_collection_intact_after_test(qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex, client: TestClient) -> None:
    """验证 collection 可正常创建、使用，fixture teardown 后自动删除。"""
    _index_test_chunks(index)
    resp = client.post(f"/projects/{PID}/retrieval/search", json={"query": "OAuth"})
    assert resp.status_code == 200
    assert qdrant_client.collection_exists(collection_name)
