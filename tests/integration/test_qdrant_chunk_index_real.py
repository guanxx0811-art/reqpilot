"""QdrantChunkIndex 真实 Qdrant 集成测试。

仅依赖真实 Qdrant 容器（localhost:6333），不连接 PostgreSQL，不调用真实 embedding。
每测试使用唯一 collection，结束删除，不触碰默认 reqpilot_chunks。
验证一律通过真实 QdrantClient 的 count/scroll/retrieve/filter 进行，不复用被测对象的 search。
"""

from __future__ import annotations

from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, FieldCondition, Filter, MatchValue, VectorParams

from reqpilot.application.ingestion.models import Chunk, make_chunk_id
from reqpilot.domain.errors import ChunkIndexError
from reqpilot.infrastructure.vector.qdrant_chunk_index import QdrantChunkIndex

QDRANT_URL = "http://localhost:6333"
VECTOR_SIZE = 4


def _vec(seed: int) -> list[float]:
    """确定性 VECTOR_SIZE 维向量；seed>=1 避免零向量。"""
    assert seed >= 1
    return [float((seed >> i) & 1) for i in range(VECTOR_SIZE)]


def _chunk(
    *,
    project_id: UUID,
    document_id: UUID,
    version_id: UUID,
    index: int,
    text: str = "hello world",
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


def _must(key: str, value: object) -> Filter:
    return Filter(must=[FieldCondition(key=key, match=MatchValue(value=value))])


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
    return QdrantChunkIndex(
        client=qdrant_client,
        collection_name=collection_name,
        vector_size=VECTOR_SIZE,
    )


def _count(qdrant_client: QdrantClient, collection: str, flt: Filter | None = None) -> int:
    return qdrant_client.count(collection_name=collection, count_filter=flt, exact=True).count


def _scroll(
    qdrant_client: QdrantClient, collection: str, flt: Filter | None = None
) -> list[object]:
    points, _ = qdrant_client.scroll(
        collection_name=collection, scroll_filter=flt, limit=100, with_payload=True
    )
    return points


def test_ensure_collection_creates_with_configured_vector(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()

    assert qdrant_client.collection_exists(collection_name) is True
    info = qdrant_client.get_collection(collection_name)
    vp = info.config.params.vectors
    assert isinstance(vp, VectorParams)
    assert vp.size == VECTOR_SIZE
    assert vp.distance == Distance.COSINE
    assert _count(qdrant_client, collection_name) == 0


def test_ensure_collection_idempotent_on_repeat(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()
    index.ensure_collection()

    assert qdrant_client.collection_exists(collection_name) is True
    assert _count(qdrant_client, collection_name) == 0


def test_ensure_collection_rejects_dimension_mismatch(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    qdrant_client.create_collection(
        collection_name,
        vectors_config=VectorParams(size=VECTOR_SIZE * 2, distance=Distance.COSINE),
    )

    with pytest.raises(ChunkIndexError):
        index.ensure_collection()


def test_upsert_persists_vectors_and_payload(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()
    project_id = uuid4()
    document_id = uuid4()
    version_id = uuid4()
    chunks = [
        _chunk(
            project_id=project_id,
            document_id=document_id,
            version_id=version_id,
            index=0,
        ),
        _chunk(
            project_id=project_id,
            document_id=document_id,
            version_id=version_id,
            index=1,
            text="second chunk",
        ),
    ]
    vectors = [_vec(1), _vec(2)]

    index.upsert_chunks(chunks, vectors)

    # wait=True 生效：upsert 返回后立即可见，无最终一致性延迟。
    assert _count(qdrant_client, collection_name) == 2
    retrieved = qdrant_client.retrieve(
        collection_name, ids=[str(chunks[0].id)], with_payload=True, with_vectors=True
    )
    assert len(retrieved) == 1
    point = retrieved[0]
    assert point.payload["text"] == chunks[0].text
    assert point.payload["project_id"] == str(project_id)
    assert point.payload["document_id"] == str(document_id)
    assert point.payload["document_version_id"] == str(version_id)
    assert point.payload["chunk_index"] == 0
    assert point.vector == vectors[0]


def test_project_id_filter_isolates_strictly(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()
    project_a = uuid4()
    project_b = uuid4()
    document_id = uuid4()
    version_a = uuid4()
    version_b = uuid4()
    index.upsert_chunks(
        [
            _chunk(project_id=project_a, document_id=document_id, version_id=version_a, index=0),
            _chunk(project_id=project_a, document_id=document_id, version_id=version_a, index=1),
        ],
        [_vec(1), _vec(2)],
    )
    index.upsert_chunks(
        [_chunk(project_id=project_b, document_id=document_id, version_id=version_b, index=0)],
        [_vec(3)],
    )

    assert _count(qdrant_client, collection_name) == 3
    assert _count(qdrant_client, collection_name, _must("project_id", str(project_a))) == 2
    assert _count(qdrant_client, collection_name, _must("project_id", str(project_b))) == 1
    a_points = _scroll(qdrant_client, collection_name, _must("project_id", str(project_a)))
    assert {p.payload["project_id"] for p in a_points} == {str(project_a)}
    assert {p.payload["document_version_id"] for p in a_points} == {str(version_a)}


def test_delete_document_version_removes_only_that_version(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()
    project_id = uuid4()
    document_id = uuid4()
    version_one = uuid4()
    version_two = uuid4()
    index.upsert_chunks(
        [
            _chunk(project_id=project_id, document_id=document_id, version_id=version_one, index=0),
            _chunk(project_id=project_id, document_id=document_id, version_id=version_one, index=1),
        ],
        [_vec(1), _vec(2)],
    )
    index.upsert_chunks(
        [_chunk(project_id=project_id, document_id=document_id, version_id=version_two, index=0)],
        [_vec(3)],
    )

    index.delete_document_version(project_id, version_one)

    # wait=True 生效：delete 返回后立即一致。
    assert _count(qdrant_client, collection_name) == 1
    remaining = _scroll(qdrant_client, collection_name)
    assert remaining[0].payload["document_version_id"] == str(version_two)


def test_delete_document_removes_only_that_project_document(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()
    project_a = uuid4()
    project_b = uuid4()
    doc_a = uuid4()
    doc_b = uuid4()
    version_a = uuid4()
    version_b = uuid4()
    index.upsert_chunks(
        [
            _chunk(project_id=project_a, document_id=doc_a, version_id=version_a, index=0),
            _chunk(project_id=project_a, document_id=doc_a, version_id=version_a, index=1),
        ],
        [_vec(1), _vec(2)],
    )
    index.upsert_chunks(
        [_chunk(project_id=project_b, document_id=doc_b, version_id=version_b, index=0)],
        [_vec(3)],
    )

    index.delete_document(project_a, doc_a)

    assert _count(qdrant_client, collection_name) == 1
    remaining = _scroll(qdrant_client, collection_name)
    assert remaining[0].payload["project_id"] == str(project_b)
    assert remaining[0].payload["document_id"] == str(doc_b)


def test_rebuild_after_delete_version_re_upserts_cleanly(
    qdrant_client: QdrantClient, collection_name: str, index: QdrantChunkIndex
) -> None:
    index.ensure_collection()
    project_id = uuid4()
    document_id = uuid4()
    version_id = uuid4()
    original = [
        _chunk(
            project_id=project_id,
            document_id=document_id,
            version_id=version_id,
            index=0,
            text="old",
        ),
        _chunk(
            project_id=project_id,
            document_id=document_id,
            version_id=version_id,
            index=1,
            text="old",
        ),
    ]
    index.upsert_chunks(original, [_vec(1), _vec(2)])

    index.delete_document_version(project_id, version_id)
    assert _count(qdrant_client, collection_name) == 0

    rebuilt = [
        _chunk(
            project_id=project_id,
            document_id=document_id,
            version_id=version_id,
            index=0,
            text="new",
        ),
        _chunk(
            project_id=project_id,
            document_id=document_id,
            version_id=version_id,
            index=1,
            text="new",
        ),
    ]
    index.upsert_chunks(rebuilt, [_vec(5), _vec(6)])

    assert _count(qdrant_client, collection_name) == 2
    points = _scroll(qdrant_client, collection_name)
    assert {p.payload["text"] for p in points} == {"new"}
    # 同一 chunk_id 被覆盖，无残留旧向量。
    assert {str(p.id) for p in points} == {str(c.id) for c in rebuilt}
