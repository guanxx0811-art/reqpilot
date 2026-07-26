"""B6 retrieval route 测试——TestClient + dependency override，不访问真实模型/Qdrant。"""

from __future__ import annotations

from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from apps.api.dependencies import build_orchestrated_retrieval_service
from apps.api.main import app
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


@pytest.fixture(autouse=True)
def _reset_overrides() -> Iterator[None]:
    """每个测试前后清理 dependency overrides。"""
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def client() -> Iterator[TestClient]:
    """创建 TestClient，并为 422 验证测试预设 fake service 避免依赖解析失败。"""
    pid = UUID("00000000-0000-0000-0000-000000000001")
    fake = _FakeOrchestratedService(result=_make_result(pid))
    app.dependency_overrides[build_orchestrated_retrieval_service] = lambda: fake
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


# ------------------------------------------------------------------ #
# 正常路径
# ------------------------------------------------------------------ #


def test_normal_200(client: TestClient) -> None:
    pid = UUID("00000000-0000-0000-0000-000000000001")
    fake = _FakeOrchestratedService(result=_make_result(pid))
    app.dependency_overrides[build_orchestrated_retrieval_service] = lambda: fake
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
    app.dependency_overrides[build_orchestrated_retrieval_service] = lambda: fake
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
    app.dependency_overrides[build_orchestrated_retrieval_service] = lambda: fake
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
    app.dependency_overrides[build_orchestrated_retrieval_service] = lambda: fake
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
    app.dependency_overrides[build_orchestrated_retrieval_service] = lambda: fake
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
    app.dependency_overrides[build_orchestrated_retrieval_service] = lambda: fake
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
    app.dependency_overrides[build_orchestrated_retrieval_service] = lambda: fake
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


# ------------------------------------------------------------------ #
# Cross-project isolation → 500
# ------------------------------------------------------------------ #


def test_cross_project_evidence_500(client: TestClient) -> None:
    """Fake service 返回跨项目 Evidence → 500 retrieval_schema_error。"""
    pid = UUID("00000000-0000-0000-0000-000000000001")
    cross_pid = UUID("00000000-0000-0000-0000-000000000099")
    cross_chunk = _scored(
        project_id=cross_pid, chunk_id=UUID("a0000000-0000-0000-0000-000000000099")
    )
    result = _make_result(cross_pid, evidence_chunks=[cross_chunk])
    fake = _FakeOrchestratedService(result=result)
    app.dependency_overrides[build_orchestrated_retrieval_service] = lambda: fake
    try:
        resp = client.post(f"/projects/{pid}/retrieval/search", json={"query": "test"})
        assert resp.status_code == 500
        body = resp.json()
        assert body["error_code"] == "retrieval_schema_error"
        assert "X-Request-ID" in resp.headers
        # 不返回跨项目文本或 UUID
        assert str(cross_pid) not in str(body)
    finally:
        app.dependency_overrides.clear()


# ------------------------------------------------------------------ #
# OpenAPI error schemas
# ------------------------------------------------------------------ #


def test_openapi_error_schemas(client: TestClient) -> None:
    """验证 OpenAPI 中 500/502/503 引用 ApiErrorResponse。"""
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    paths = resp.json()["paths"]
    route = paths["/projects/{project_id}/retrieval/search"]
    responses = route["post"]["responses"]

    # 200 schema
    assert "200" in responses
    assert "RetrievalSearchResponse" in str(responses["200"])

    # 500/502/503 应引用 ApiErrorResponse
    for code in ["500", "502", "503"]:
        assert code in responses, f"{code} not in responses"
        ref = responses[code]
        assert "ApiErrorResponse" in str(ref), f"{code}: {ref}"

    # 422 保持 FastAPI 默认 structure
    assert "422" in responses
    # 不引用 ApiErrorResponse
    assert "ApiErrorResponse" not in str(responses["422"])


# ------------------------------------------------------------------ #
# Request ID in logs
# ------------------------------------------------------------------ #


def test_log_contains_request_id(client: TestClient) -> None:
    """正常请求日志包含 request_id，不包含 query 全文。"""
    import logging
    from unittest.mock import patch

    pid = UUID("00000000-0000-0000-0000-000000000001")

    logger = logging.getLogger("apps.api.routers.retrieval")
    with patch.object(logger, "info") as mock_info:
        resp = client.post(
            f"/projects/{pid}/retrieval/search",
            json={"query": "some specific query text"},
        )
        assert resp.status_code == 200
        assert "X-Request-ID" in resp.headers

        # 至少有一条 info 日志
        assert mock_info.call_count >= 1, f"mock_info.call_count={mock_info.call_count}"

        # 收集所有 info 调用的消息
        all_log_msgs = " ".join(
            " ".join(str(a) for a in call_args[0]) for call_args in mock_info.call_args_list
        )
        assert "request_id=" in all_log_msgs, f"log_msgs: {all_log_msgs!r}"
        # 不应包含 query 全文
        assert "some specific query text" not in all_log_msgs
        # 不应包含 API key
        assert "api_key" not in all_log_msgs.lower()
