"""QdrantChunkIndex：基于 qdrant-client 的 Chunk 向量索引实现。

point ID 使用 Chunk.id 的 UUID 字符串，payload 含完整定位与 metadata。
网络调用仅在显式方法调用时发生，构造对象不连接 Qdrant。
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import cast
from uuid import UUID

from qdrant_client import QdrantClient
from qdrant_client.http.models import (
    Condition,
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    VectorParams,
)

from reqpilot.application.ingestion.models import Chunk, to_json_compatible
from reqpilot.domain.errors import ChunkIndexError


class QdrantChunkIndex:
    """Qdrant 实现的 Chunk 向量索引。"""

    def __init__(
        self,
        *,
        client: QdrantClient,
        collection_name: str = "reqpilot_chunks",
        vector_size: int = 1024,
    ) -> None:
        if not collection_name.strip():
            raise ValueError("collection_name 不能为空白")
        if vector_size <= 0:
            raise ValueError("vector_size 必须 > 0")
        self._client = client
        self._collection = collection_name
        self._size = vector_size
        self._distance = Distance.COSINE

    def ensure_collection(self) -> None:
        if self._call(lambda: self._client.collection_exists(self._collection)):
            info = self._call(lambda: self._client.get_collection(self._collection))
            vp = self._extract_vector_params(info)
            if vp.size != self._size or vp.distance != self._distance:
                raise ChunkIndexError("collection 维度或距离不一致")
            return
        self._call(
            lambda: self._client.create_collection(
                self._collection,
                vectors_config=VectorParams(size=self._size, distance=self._distance),
            )
        )

    def upsert_chunks(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        if len(chunks) != len(vectors):
            raise ChunkIndexError("chunks 与 vectors 数量不一致")
        if not chunks:
            return
        points: list[PointStruct] = []
        for chunk, vec in zip(chunks, vectors, strict=True):
            validated = self._validate_vector(vec)
            points.append(
                PointStruct(
                    id=str(chunk.id),
                    vector=validated,
                    payload=self._build_payload(chunk),
                )
            )
        self._call(lambda: self._client.upsert(self._collection, points=points, wait=True))

    def delete_document_version(self, project_id: UUID, document_version_id: UUID) -> None:
        flt = self._filter(
            ("project_id", str(project_id)),
            ("document_version_id", str(document_version_id)),
        )
        self._call(lambda: self._client.delete(self._collection, points_selector=flt, wait=True))

    def delete_document(self, project_id: UUID, document_id: UUID) -> None:
        flt = self._filter(
            ("project_id", str(project_id)),
            ("document_id", str(document_id)),
        )
        self._call(lambda: self._client.delete(self._collection, points_selector=flt, wait=True))

    def search(self, project_id: UUID, query_vector: list[float], limit: int) -> list[Chunk]:
        if limit <= 0:
            raise ChunkIndexError("limit 必须 > 0")
        validated = self._validate_vector(query_vector)
        flt = self._filter(("project_id", str(project_id)))
        resp = self._call(
            lambda: self._client.query_points(
                self._collection,
                query=validated,
                query_filter=flt,
                limit=limit,
            )
        )
        chunks: list[Chunk] = []
        for point in resp.points:
            chunks.append(self._point_to_chunk(point))
        return chunks

    def _validate_vector(self, vec: list[float]) -> list[float]:
        if len(vec) != self._size:
            raise ChunkIndexError("向量维度不符")
        out: list[float] = []
        for x in vec:
            if isinstance(x, bool):
                raise ChunkIndexError("向量元素非法")
            if not isinstance(x, int | float):
                raise ChunkIndexError("向量元素非法")
            fx = float(x)
            if not math.isfinite(fx):
                raise ChunkIndexError("向量元素非法")
            out.append(fx)
        return out

    def _filter(self, *conditions: tuple[str, str]) -> Filter:
        must = [FieldCondition(key=k, match=MatchValue(value=v)) for k, v in conditions]
        return Filter(must=cast("list[Condition]", must))

    def _build_payload(self, chunk: Chunk) -> dict[str, object]:
        return {
            "project_id": str(chunk.project_id),
            "document_id": str(chunk.document_id),
            "document_version_id": str(chunk.document_version_id),
            "chunk_index": chunk.chunk_index,
            "text": chunk.text,
            "source_type": chunk.source_type,
            "char_count": chunk.char_count,
            "page_number": chunk.page_number,
            "slide_number": chunk.slide_number,
            "sheet_name": chunk.sheet_name,
            "cell_range": chunk.cell_range,
            "heading_path": list(chunk.heading_path),
            "source_metadata": to_json_compatible(chunk.source_metadata),
        }

    def _extract_vector_params(self, info: object) -> VectorParams:
        config = getattr(info, "config", None)
        params = getattr(config, "params", None)
        vectors = getattr(params, "vectors", None)
        if isinstance(vectors, VectorParams):
            return vectors
        raise ChunkIndexError("collection 向量配置无法识别")

    def _point_to_chunk(self, point: object) -> Chunk:
        payload = getattr(point, "payload", None)
        if not isinstance(payload, dict):
            raise ChunkIndexError("索引 payload 损坏")
        pid = getattr(point, "id", None)
        try:
            chunk_id = pid if isinstance(pid, UUID) else UUID(str(pid))
            text = str(payload["text"])
            return Chunk(
                id=chunk_id,
                project_id=UUID(str(payload["project_id"])),
                document_id=UUID(str(payload["document_id"])),
                document_version_id=UUID(str(payload["document_version_id"])),
                chunk_index=int(payload["chunk_index"]),
                text=text,
                source_type=str(payload["source_type"]),
                char_count=int(payload.get("char_count", len(text))),
                page_number=cast("int | None", payload.get("page_number")),
                slide_number=cast("int | None", payload.get("slide_number")),
                sheet_name=cast("str | None", payload.get("sheet_name")),
                cell_range=cast("str | None", payload.get("cell_range")),
                heading_path=tuple(cast("list[str]", payload.get("heading_path") or [])),
                source_metadata=cast("dict[str, object]", payload.get("source_metadata") or {}),
            )
        except (KeyError, ValueError, TypeError, AttributeError):
            raise ChunkIndexError("索引 payload 损坏") from None

    def _call[T](self, op: Callable[[], T]) -> T:
        try:
            return op()
        except ChunkIndexError:
            raise
        except Exception:
            raise ChunkIndexError("qdrant 操作失败") from None
