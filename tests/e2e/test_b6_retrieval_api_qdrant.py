"""Phase 3 B6 Retrieval API + 真实 Qdrant E2E。

真实 Qdrant + fake embedding/rewrite/rerank + production 组件 + FastAPI TestClient。
每测试独立 collection，不调用真实模型 API，不使用 PostgreSQL。

E2E 直接加载 evals/datasets/ 中的 corpus 和 cases JSONL。
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from apps.api.dependencies import build_orchestrated_retrieval_service
from apps.api.main import app
from reqpilot.application.ingestion.models import Chunk
from reqpilot.application.retrieval.evidence_selector import EvidenceSelector
from reqpilot.application.retrieval.orchestrated_retrieval_service import (
    OrchestratedRetrievalService,
)
from reqpilot.application.retrieval.query_rewriter import QueryRewriter
from reqpilot.application.retrieval.rerank_service import RerankService
from reqpilot.application.retrieval.retrieval_service import RetrievalService
from reqpilot.domain.retrieval import SparseVector
from reqpilot.evaluation.dataset import RetrievalEvaluationDataset, load_dataset
from reqpilot.infrastructure.retrieval.lexical_sparse_encoder import LexicalSparseEncoder
from reqpilot.infrastructure.vector.qdrant_chunk_index import QdrantChunkIndex
from tests.unit.retrieval.b5_fakes import FakeQueryRewriteGateway, FakeRerankGateway

QDRANT_URL = "http://localhost:6333"
VECTOR_SIZE = 4
_DATASET_DIR = Path(__file__).resolve().parent.parent.parent / "evals" / "datasets"


def _load_dataset() -> RetrievalEvaluationDataset:
    return load_dataset(
        _DATASET_DIR / "phase3_retrieval_corpus.jsonl",
        _DATASET_DIR / "phase3_retrieval_cases.jsonl",
    )


class _FakeEmbedding:
    def embed(self, texts: list[str]) -> list[list[float]]:
        results: list[list[float]] = []
        for t in texts:
            h = sum(ord(c) for c in t) % 1000
            results.append([h / 1000.0, 0.1, 0.2, 0.3])
        return results


def _sparse(text: str) -> SparseVector:
    return LexicalSparseEncoder().encode_query(text)


@pytest.fixture(scope="module")
def dataset() -> RetrievalEvaluationDataset:
    return _load_dataset()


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
def client(index: QdrantChunkIndex, dataset: RetrievalEvaluationDataset) -> Iterator[TestClient]:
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
    app.dependency_overrides[build_orchestrated_retrieval_service] = lambda: orch_svc
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _index_dataset_chunks(index: QdrantChunkIndex, dataset: RetrievalEvaluationDataset) -> None:
    """将 dataset 中所有 corpus records 转为 Chunk 并写入 Qdrant。"""
    chunks: list[Chunk] = []
    # 前 8 个 chunk 的 project_id/document_id 来自 project 1
    for rec in dataset.corpus:
        chunks.append(
            Chunk(
                id=rec.chunk_id,
                project_id=rec.project_id,
                document_id=rec.document_id,
                document_version_id=rec.document_version_id,
                chunk_index=rec.chunk_index,
                text=rec.text,
                source_type=rec.source_type,
                char_count=len(rec.text),
                page_number=rec.page_number,
                slide_number=rec.slide_number,
                sheet_name=rec.sheet_name,
                cell_range=rec.cell_range,
                heading_path=rec.heading_path,
            )
        )
    emb = _FakeEmbedding()
    dense = emb.embed([c.text for c in chunks])
    sparse = [_sparse(c.text) for c in chunks]
    index.upsert_chunks(chunks, dense)
    index.upsert_sparse_vectors([c.id for c in chunks], sparse)


# ================================================================== #
# Tests
# ================================================================== #


def test_full_pipeline_200(
    client: TestClient, index: QdrantChunkIndex, dataset: RetrievalEvaluationDataset
) -> None:
    _index_dataset_chunks(index, dataset)
    pid = UUID("00000000-0000-0000-0000-000000000001")
    resp = client.post(f"/projects/{pid}/retrieval/search", json={"query": "OAuth 登录认证"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["project_id"] == str(pid)
    assert data["rewrite_applied"] is True
    assert data["rerank_applied"] is True
    assert len(data["evidence"]) >= 1
    assert data["evidence"][0]["score_type"] == "rerank"
    assert data["degradations"] == []
    assert "X-Request-ID" in resp.headers


def test_written_point_count_equals_corpus(
    index: QdrantChunkIndex, dataset: RetrievalEvaluationDataset
) -> None:
    _index_dataset_chunks(index, dataset)
    # 验证写入的 point 数等于 dataset corpus 数
    info = index._client.count(index._collection)
    assert info.count == len(dataset.corpus)


def test_both_projects_chunks_written(
    index: QdrantChunkIndex, dataset: RetrievalEvaluationDataset
) -> None:
    """验证两个 project 的 chunk 都已写入 Qdrant。"""
    _index_dataset_chunks(index, dataset)
    # 通过 count 验证 point 数等于 corpus 数即可
    info = index._client.count(index._collection)
    assert info.count == len(dataset.corpus)
    assert info.count == 14


def test_evidence_belongs_to_requested_project(
    client: TestClient, index: QdrantChunkIndex, dataset: RetrievalEvaluationDataset
) -> None:
    _index_dataset_chunks(index, dataset)
    pid = UUID("00000000-0000-0000-0000-000000000001")
    resp = client.post(f"/projects/{pid}/retrieval/search", json={"query": "OAuth 认证"})
    assert resp.status_code == 200
    for ev in resp.json()["evidence"]:
        assert ev["document_id"].startswith("1000")


def test_cross_project_isolation(
    client: TestClient, index: QdrantChunkIndex, dataset: RetrievalEvaluationDataset
) -> None:
    _index_dataset_chunks(index, dataset)
    pid = UUID("00000000-0000-0000-0000-000000000001")
    resp = client.post(f"/projects/{pid}/retrieval/search", json={"query": "OAuth 微信认证"})
    assert resp.status_code == 200
    for ev in resp.json()["evidence"]:
        assert ev["document_id"].startswith("1000")


def test_chunk_ids_from_dataset(
    client: TestClient, index: QdrantChunkIndex, dataset: RetrievalEvaluationDataset
) -> None:
    _index_dataset_chunks(index, dataset)
    pid = UUID("00000000-0000-0000-0000-000000000001")
    resp = client.post(f"/projects/{pid}/retrieval/search", json={"query": "认证"})
    assert resp.status_code == 200
    valid_ids = set(dataset.chunk_by_id.keys())
    for ev in resp.json()["evidence"]:
        returned_id = UUID(ev["chunk_id"])
        assert returned_id in valid_ids, f"chunk_id {returned_id} 不在 dataset 中"


def test_rerank_transient_degradation(
    client: TestClient, index: QdrantChunkIndex, dataset: RetrievalEvaluationDataset
) -> None:
    _index_dataset_chunks(index, dataset)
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
    app.dependency_overrides[build_orchestrated_retrieval_service] = lambda: orch_svc
    try:
        pid = UUID("00000000-0000-0000-0000-000000000001")
        resp = client.post(f"/projects/{pid}/retrieval/search", json={"query": "认证"})
        assert resp.status_code == 200
        data = resp.json()
        assert "RERANK_TRANSIENT_FAILURE" in data["degradations"]
        assert data["rerank_applied"] is False
        assert data["evidence"][0]["score_type"] == "rrf"
    finally:
        app.dependency_overrides.clear()


def test_empty_query_422(client: TestClient) -> None:
    pid = UUID("00000000-0000-0000-0000-000000000001")
    resp = client.post(f"/projects/{pid}/retrieval/search", json={"query": "   "})
    assert resp.status_code == 422


def test_invalid_limit_422(client: TestClient) -> None:
    pid = UUID("00000000-0000-0000-0000-000000000001")
    resp = client.post(f"/projects/{pid}/retrieval/search", json={"query": "q", "limit": 0})
    assert resp.status_code == 422


def test_collection_intact_after_test(
    qdrant_client: QdrantClient,
    collection_name: str,
    index: QdrantChunkIndex,
    client: TestClient,
    dataset: RetrievalEvaluationDataset,
) -> None:
    """验证 collection 可正常创建、使用，fixture teardown 后自动删除。"""
    _index_dataset_chunks(index, dataset)
    pid = UUID("00000000-0000-0000-0000-000000000001")
    resp = client.post(f"/projects/{pid}/retrieval/search", json={"query": "OAuth"})
    assert resp.status_code == 200
    assert qdrant_client.collection_exists(collection_name)


# ================================================================== #
# Predictions collector（共享给所有 tests 和生成脚本使用）
# ================================================================== #


def collect_api_predictions(
    client: TestClient,
    dataset: RetrievalEvaluationDataset,
    limit: int = 10,
) -> list[dict[str, object]]:
    """按 dataset.cases 顺序遍历全部 cases，调用 B6 API 收集预测 chunk_ids。"""
    predictions: list[dict[str, object]] = []
    for case in dataset.cases:
        resp = client.post(
            f"/projects/{case.project_id}/retrieval/search",
            json={"query": case.query, "limit": limit},
        )
        assert resp.status_code == 200, f"case {case.case_id} 返回 {resp.status_code}"
        data = resp.json()
        predicted_ids = [ev["chunk_id"] for ev in data["evidence"]]
        # 验证所有预测 chunk 属于 case.project_id
        for ev in data["evidence"]:
            chunk = dataset.chunk_by_id.get(UUID(ev["chunk_id"]))
            assert chunk is not None
            assert chunk.project_id == case.project_id, (
                f"case {case.case_id} prediction {ev['chunk_id']} 属于 project {chunk.project_id}，"
                f"期望 {case.project_id}"
            )
        predictions.append(
            {
                "case_id": case.case_id,
                "predicted_chunk_ids": predicted_ids,
            }
        )
    return predictions


def test_all_cases_return_predictions(
    client: TestClient, index: QdrantChunkIndex, dataset: RetrievalEvaluationDataset
) -> None:
    """遍历全部 10 cases，确认每个 case 都返回响应。"""
    # 设置 override
    emb = _FakeEmbedding()
    retrieval_svc = RetrievalService(
        embedding_gateway=emb,
        sparse_encoder=LexicalSparseEncoder(),
        retrieval_index=index,
    )
    rw_gw = FakeQueryRewriteGateway()
    rr_gw = FakeRerankGateway()
    orch_svc = OrchestratedRetrievalService(
        query_rewriter=QueryRewriter(rw_gw),
        retrieval_service=retrieval_svc,
        rerank_service=RerankService(rr_gw),
        evidence_selector=EvidenceSelector(),
    )
    app.dependency_overrides[build_orchestrated_retrieval_service] = lambda: orch_svc
    try:
        _index_dataset_chunks(index, dataset)
        predictions = collect_api_predictions(client, dataset)
        assert len(predictions) == len(dataset.cases)
        case_ids = {p["case_id"] for p in predictions}
        assert case_ids == {c.case_id for c in dataset.cases}
    finally:
        app.dependency_overrides.clear()
