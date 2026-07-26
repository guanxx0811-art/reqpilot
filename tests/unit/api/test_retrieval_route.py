"""B6 retrieval route 测试——TestClient + dependency override，不访问真实模型/Qdrant。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app
from apps.api.routers.retrieval import _get_orchestrated_service
from reqpilot.domain.errors import (
    ChunkIndexError,
    EmbeddingError,
    ModelAuthenticationError,
    ModelConfigurationError,
    ModelProtocolError,
    ModelRateLimitError,
    ModelTransientError,
    SparseEncodingError,
    ValidationError,
)
from reqpilot.domain.retrieval import (
    DegradationCode,
    EvidenceCandidate,
    OrchestratedRetrievalResult,
    RetrievalQuery,
    ScoredChunk,
)


def _scored(**kw: object) -> ScoredChunk:
    defaults: dict[str, object] = {
        "project_id": uuid4(),
        "document_id": uuid4(),
        "document_version_id": uuid4(),
        "chunk_id": uuid4(),
        "chunk_index": 0,
        "text": "test content",
        "source_type": "paragraph",
        "char_count": 12,
        "score": 0.95,
    }
    defaults.update({k: v for k, v in kw.items() if v is not None})
    return ScoredChunk(**defaults)  # type: ignore[arg-type]


def _make_result(
    project_id: UUID,
    *,
    rewrite_applied: bool = True,
    rerank_applied: bool = True,
    degradations: tuple[DegradationCode, ...] = (),
    evidence_chunks: list[ScoredChunk] | None = None,
) -> OrchestratedRetrievalResult:
    if evidence_chunks is None:
        evidence_chunks = [_scored(project_id=project_id)]
    evidence = tuple(
        EvidenceCandidate(chunk=sc, reference=f"ref:{sc.chunk_id}") for sc in evidence_chunks
    )
    return OrchestratedRetrievalResult(
        original_query="test query",
        effective_query="rewritten test query",
        rewrite_applied=rewrite_applied,
        rerank_applied=rerank_applied,
        degradations=degradations,
        evidence=evidence,
        reranked_chunks=(),
    )


class _FakeOrchestratedService:
    def __init__(
        self, result: OrchestratedRetrievalResult | None = None, fail_with: Exception | None = None
    ) -> None:
        self.result = result
        self.fail_with = fail_with
        self.calls: list[RetrievalQuery] = []

    def search(self, query: RetrievalQuery) -> OrchestratedRetrievalResult:
        self.calls.append(query)
        if self.fail_with:
            raise self.fail_with
        if self.result:
            return self.result
        return _make_result(query.project_id)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


# ------------------------------------------------------------------ #
# 正常路径
# ------------------------------------------------------------------ #


def test_normal_200(client: TestClient) -> None:
    pid = UUID("00000000-0000-0000-0000-000000000001")
    fake = _FakeOrchestratedService(result=_make_result(pid))
    app.dependency_overrides[_get_orchestrated_service] = lambda: fake
    try:
        resp = client.post(f"/projects/{pid}/retrieval/search", json={"query": "test"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["project_id"] == str(pid)
        assert data["rewrite_applied"] is True
        assert data["rerank_applied"] is True
        assert len(data["evidence"]) == 1
        assert data["evidence"][0]["score_type"] == "rerank"
        assert "X-Request-ID" in resp.headers
    finally:
        app.dependency_overrides.clear()


def test_empty_evidence_200(client: TestClient) -> None:
    pid = UUID("00000000-0000-0000-0000-000000000001")
    result = _make_result(pid, evidence_chunks=[])
    fake = _FakeOrchestratedService(result=result)
    app.dependency_overrides[_get_orchestrated_service] = lambda: fake
    try:
        resp = client.post(f"/projects/{pid}/retrieval/search", json={"query": "test"})
        assert resp.status_code == 200
        assert resp.json()["evidence"] == []
    finally:
        app.dependency_overrides.clear()


def test_degradation_200(client: TestClient) -> None:
    pid = UUID("00000000-0000-0000-0000-000000000001")
    result = _make_result(
        pid,
        rerank_applied=False,
        degradations=(DegradationCode.RERANK_TRANSIENT_FAILURE,),
    )
    fake = _FakeOrchestratedService(result=result)
    app.dependency_overrides[_get_orchestrated_service] = lambda: fake
    try:
        resp = client.post(f"/projects/{pid}/retrieval/search", json={"query": "test"})
        assert resp.status_code == 200
        data = resp.json()
        assert "RERANK_TRANSIENT_FAILURE" in data["degradations"]
        assert data["evidence"][0]["score_type"] == "rrf"
    finally:
        app.dependency_overrides.clear()


def test_limit_passed_to_service(client: TestClient) -> None:
    pid = UUID("00000000-0000-0000-0000-000000000001")
    fake = _FakeOrchestratedService()
    app.dependency_overrides[_get_orchestrated_service] = lambda: fake
    try:
        client.post(f"/projects/{pid}/retrieval/search", json={"query": "q", "limit": 5})
        assert fake.calls[0].limit == 5
        assert fake.calls[0].project_id == pid
    finally:
        app.dependency_overrides.clear()


# ------------------------------------------------------------------ #
# Request validation
# ------------------------------------------------------------------ #


def test_422_blank_query(client: TestClient) -> None:
    resp = client.post(
        "/projects/00000000-0000-0000-0000-000000000001/retrieval/search",
        json={"query": "   "},
    )
    assert resp.status_code == 422


def test_422_limit_0(client: TestClient) -> None:
    resp = client.post(
        "/projects/00000000-0000-0000-0000-000000000001/retrieval/search",
        json={"query": "q", "limit": 0},
    )
    assert resp.status_code == 422


def test_422_limit_101(client: TestClient) -> None:
    resp = client.post(
        "/projects/00000000-0000-0000-0000-000000000001/retrieval/search",
        json={"query": "q", "limit": 101},
    )
    assert resp.status_code == 422


def test_422_extra_field(client: TestClient) -> None:
    resp = client.post(
        "/projects/00000000-0000-0000-0000-000000000001/retrieval/search",
        json={"query": "q", "extra": "bad"},
    )
    assert resp.status_code == 422


# ------------------------------------------------------------------ #
# Error handling
# ------------------------------------------------------------------ #


def _error_client(exc: Exception) -> TestClient:
    fake = _FakeOrchestratedService(fail_with=exc)
    app.dependency_overrides[_get_orchestrated_service] = lambda: fake
    return TestClient(app)


def _assert_error(resp, expected_status: int, expected_code: str) -> None:
    assert resp.status_code == expected_status
    body = resp.json()
    assert body["error_code"] == expected_code
    assert "X-Request-ID" in resp.headers
    # 不泄漏内部信息
    assert "api_key" not in str(body).lower()
    assert "secret" not in str(body).lower()
    app.dependency_overrides.clear()


def test_validation_error_422() -> None:
    c = _error_client(ValidationError("bad input"))
    resp = c.post(
        "/projects/00000000-0000-0000-0000-000000000001/retrieval/search",
        json={"query": "q"},
    )
    assert resp.status_code == 422
    assert resp.json()["error_code"] == "retrieval_validation_error"
    app.dependency_overrides.clear()


def test_embedding_error_502() -> None:
    c = _error_client(EmbeddingError("upstream fail"))
    resp = c.post(
        "/projects/00000000-0000-0000-0000-000000000001/retrieval/search",
        json={"query": "q"},
    )
    _assert_error(resp, 502, "embedding_upstream_error")


def test_chunk_index_error_503() -> None:
    c = _error_client(ChunkIndexError("qdrant down"))
    resp = c.post(
        "/projects/00000000-0000-0000-0000-000000000001/retrieval/search",
        json={"query": "q"},
    )
    _assert_error(resp, 503, "retrieval_index_unavailable")


def test_model_auth_error_502() -> None:
    c = _error_client(ModelAuthenticationError("bad key"))
    resp = c.post(
        "/projects/00000000-0000-0000-0000-000000000001/retrieval/search",
        json={"query": "q"},
    )
    _assert_error(resp, 502, "model_authentication_error")


def test_model_protocol_error_502() -> None:
    c = _error_client(ModelProtocolError("bad json"))
    resp = c.post(
        "/projects/00000000-0000-0000-0000-000000000001/retrieval/search",
        json={"query": "q"},
    )
    _assert_error(resp, 502, "model_protocol_error")


def test_model_transient_error_503() -> None:
    c = _error_client(ModelTransientError("timeout"))
    resp = c.post(
        "/projects/00000000-0000-0000-0000-000000000001/retrieval/search",
        json={"query": "q"},
    )
    _assert_error(resp, 503, "model_transient_error")


def test_model_rate_limit_503() -> None:
    c = _error_client(ModelRateLimitError("429"))
    resp = c.post(
        "/projects/00000000-0000-0000-0000-000000000001/retrieval/search",
        json={"query": "q"},
    )
    _assert_error(resp, 503, "model_rate_limited")


def test_sparse_encoding_error_500() -> None:
    c = _error_client(SparseEncodingError("encode fail"))
    resp = c.post(
        "/projects/00000000-0000-0000-0000-000000000001/retrieval/search",
        json={"query": "q"},
    )
    _assert_error(resp, 500, "sparse_encoding_error")


def test_model_config_error_500() -> None:
    c = _error_client(ModelConfigurationError("bad endpoint"))
    resp = c.post(
        "/projects/00000000-0000-0000-0000-000000000001/retrieval/search",
        json={"query": "q"},
    )
    _assert_error(resp, 500, "model_configuration_error")


def test_error_body_no_internal_details(client: TestClient) -> None:
    fake = _FakeOrchestratedService(fail_with=EmbeddingError("api_key=secret-123"))
    app.dependency_overrides[_get_orchestrated_service] = lambda: fake
    try:
        resp = client.post(
            "/projects/00000000-0000-0000-0000-000000000001/retrieval/search",
            json={"query": "test query text"},
        )
        body = resp.json()
        assert "secret-123" not in str(body)
        assert "test query text" not in str(body)
    finally:
        app.dependency_overrides.clear()


def test_request_ids_differ(client: TestClient) -> None:
    pid = UUID("00000000-0000-0000-0000-000000000001")
    fake = _FakeOrchestratedService(result=_make_result(pid))
    app.dependency_overrides[_get_orchestrated_service] = lambda: fake
    try:
        r1 = client.post(f"/projects/{pid}/retrieval/search", json={"query": "a"})
        r2 = client.post(f"/projects/{pid}/retrieval/search", json={"query": "b"})
        assert r1.headers["X-Request-ID"] != r2.headers["X-Request-ID"]
        UUID(r1.headers["X-Request-ID"])
    finally:
        app.dependency_overrides.clear()


def test_openapi_contains_route(client: TestClient) -> None:
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    paths = resp.json()["paths"]
    assert "/projects/{project_id}/retrieval/search" in paths
