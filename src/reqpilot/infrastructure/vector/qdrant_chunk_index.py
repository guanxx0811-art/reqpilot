"""QdrantChunkIndex：基于 qdrant-client 的 Chunk 向量索引实现。

point ID 使用 Chunk.id 的 UUID 字符串，payload 含完整定位与 metadata。
网络调用仅在显式方法调用时发生，构造对象不连接 Qdrant。

Phase 3 B2 起扩展为混合检索索引：
- 新建 collection 同时配置 unnamed dense vector（Phase 2 不变）与 named sparse
  vector `text_sparse`（启用 IDF modifier）。
- dense 与 sparse 分别检索，各自返回 ScoredChunk。
- sparse vector 通过 update_vectors 部分更新写入，保留既有 dense vector 与 payload。
- 既有 Phase 2 collection 缺少 sparse schema 时，sparse_search 抛 RetrievalSchemaError；
  upgrade_sparse_schema 为显式兼容性探测（Qdrant v1.18.3 不支持动态新增 vector field，
  无法原地升级），普通启动路径不自动重建。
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
    MatchAny,
    MatchValue,
    Modifier,
    PointStruct,
    PointVectors,
    SparseIndexParams,
    SparseVectorParams,
    VectorParams,
)
from qdrant_client.http.models import (
    SparseVector as QdrantSparseVector,
)

from reqpilot.application.ingestion.models import Chunk, to_json_compatible
from reqpilot.domain.errors import ChunkIndexError, DomainError, RetrievalSchemaError
from reqpilot.domain.retrieval import ScoredChunk, SparseVector

#: named sparse vector 名称。
SPARSE_VECTOR_NAME = "text_sparse"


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

    # ------------------------------------------------------------------ #
    # collection schema
    # ------------------------------------------------------------------ #

    def ensure_collection(self) -> None:
        if self._call(lambda: self._client.collection_exists(self._collection)):
            info = self._call(lambda: self._client.get_collection(self._collection))
            vp = self._extract_vector_params(info)
            if vp.size != self._size or vp.distance != self._distance:
                raise ChunkIndexError("collection 维度或距离不一致")
            # sparse schema：存在则校验 IDF 兼容；缺失视为 Phase 2 既有 collection，
            # 不自动添加，由显式 upgrade_sparse_schema 处理。
            sp = self._extract_sparse_params(info)
            if sp is not None and not self._sparse_has_idf(sp):
                raise RetrievalSchemaError("text_sparse 已存在但未启用 IDF，需重建")
            return
        self._call(
            lambda: self._client.create_collection(
                self._collection,
                vectors_config=VectorParams(size=self._size, distance=self._distance),
                sparse_vectors_config={
                    SPARSE_VECTOR_NAME: self._sparse_params(),
                },
            )
        )

    def upgrade_sparse_schema(self) -> None:
        """显式兼容性探测：验证 text_sparse schema 是否完整兼容（IDF modifier）。

        Qdrant v1.18.3 不支持向既有 collection 动态新增 vector field（vector field
        schema 在创建时固定，update_collection 仅能更新已存在 vector 的参数）。因此
        本方法只能探测当前状态，不具备原地升级能力：
        - 已存在且启用 IDF：幂等直接返回（无需任何操作）。
        - 已存在但未启用 IDF：抛 RetrievalSchemaError（需重建而非升级）。
        - 不存在：抛 RetrievalSchemaError（需重建 collection 并重新索引）。
        - 配置类型无法识别：抛 RetrievalSchemaError。

        本方法不执行 delete_collection、create_collection 或 update_collection；
        不由 ensure_collection 或启动路径自动调用。
        """
        info = self._call(lambda: self._client.get_collection(self._collection))
        sp = self._extract_sparse_params(info)
        if sp is None:
            raise RetrievalSchemaError(
                "Qdrant 不支持向既有 collection 动态新增 sparse vector，"
                "需重建 collection（新建带 text_sparse schema 的 collection 并重新索引）"
            )
        if not isinstance(sp, SparseVectorParams):
            raise RetrievalSchemaError("text_sparse 配置类型无法识别，需重建 collection")
        if not self._sparse_has_idf(sp):
            raise RetrievalSchemaError("text_sparse 已存在但未启用 IDF，需重建")

    @staticmethod
    def _sparse_params() -> SparseVectorParams:
        return SparseVectorParams(index=SparseIndexParams(), modifier=Modifier.IDF)

    def _extract_vector_params(self, info: object) -> VectorParams:
        config = getattr(info, "config", None)
        params = getattr(config, "params", None)
        vectors = getattr(params, "vectors", None)
        if isinstance(vectors, VectorParams):
            return vectors
        raise ChunkIndexError("collection 向量配置无法识别")

    def _extract_sparse_params(self, info: object) -> SparseVectorParams | None:
        """返回 text_sparse 的 SparseVectorParams；不存在或非 dict 时返回 None。"""
        config = getattr(info, "config", None)
        params = getattr(config, "params", None)
        sparse = getattr(params, "sparse_vectors", None)
        if isinstance(sparse, dict):
            return sparse.get(SPARSE_VECTOR_NAME)
        return None

    @staticmethod
    def _sparse_has_idf(sp: SparseVectorParams) -> bool:
        return getattr(sp, "modifier", None) == Modifier.IDF

    def _require_sparse_schema(self) -> None:
        """验证 collection 存在且 text_sparse schema 完整兼容（IDF modifier）。

        不依赖 ensure_collection 先调用；缺失或不兼容时抛 RetrievalSchemaError，
        不自动修改 collection。
        """
        info = self._call(lambda: self._client.get_collection(self._collection))
        sp = self._extract_sparse_params(info)
        if sp is None:
            raise RetrievalSchemaError(
                "text_sparse 未配置，需先 upgrade_sparse_schema 或重建 collection"
            )
        if not isinstance(sp, SparseVectorParams):
            raise RetrievalSchemaError("text_sparse 配置类型无法识别，需重建 collection")
        if not self._sparse_has_idf(sp):
            raise RetrievalSchemaError("text_sparse 已存在但未启用 IDF，需重建 collection")

    # ------------------------------------------------------------------ #
    # 写入 / 删除（Phase 2 行为不变）
    # ------------------------------------------------------------------ #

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

    # ------------------------------------------------------------------ #
    # 检索（Phase 2 dense + Phase 3 dense/sparse ScoredChunk）
    # ------------------------------------------------------------------ #

    def search(self, project_id: UUID, query_vector: list[float], limit: int) -> list[Chunk]:
        """Phase 2 dense 检索，返回 Chunk（不带分数）。"""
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

    def dense_search(
        self,
        project_id: UUID,
        query_vector: list[float],
        limit: int,
        *,
        document_version_ids: tuple[UUID, ...] | None = None,
    ) -> list[ScoredChunk]:
        """按 project_id 过滤的稠密向量检索。

        document_version_ids 非空时附加版本过滤。
        """
        if limit <= 0:
            raise ChunkIndexError("limit 必须 > 0")
        validated = self._validate_vector(query_vector)
        flt = self._build_search_filter(project_id, document_version_ids)
        resp = self._call(
            lambda: self._client.query_points(
                self._collection,
                query=validated,
                query_filter=flt,
                limit=limit,
            )
        )
        return [self._point_to_scored_chunk(p) for p in resp.points]

    def sparse_search(
        self,
        project_id: UUID,
        query_vector: SparseVector,
        limit: int,
        *,
        document_version_ids: tuple[UUID, ...] | None = None,
    ) -> list[ScoredChunk]:
        """按 project_id 过滤的稀疏向量（BM25）检索。

        document_version_ids 非空时附加版本过滤。
        """
        if limit <= 0:
            raise ChunkIndexError("limit 必须 > 0")
        if query_vector.is_empty:
            return []
        self._require_sparse_schema()
        qv = self._to_qdrant_sparse(query_vector)
        flt = self._build_search_filter(project_id, document_version_ids)
        resp = self._call(
            lambda: self._client.query_points(
                self._collection,
                query=qv,
                using=SPARSE_VECTOR_NAME,
                query_filter=flt,
                limit=limit,
            )
        )
        return [self._point_to_scored_chunk(p) for p in resp.points]

    def _build_search_filter(
        self,
        project_id: UUID,
        document_version_ids: tuple[UUID, ...] | None,
    ) -> Filter:
        """构造检索 filter：始终按 project_id 过滤。

        若 document_version_ids 非空，附加版本 IN 过滤。
        """
        if document_version_ids:
            version_condition = FieldCondition(
                key="document_version_id",
                match=MatchAny(any=[str(vid) for vid in document_version_ids]),
            )
            proj_condition = FieldCondition(
                key="project_id", match=MatchValue(value=str(project_id))
            )
            return Filter(must=cast("list[Condition]", [proj_condition, version_condition]))
        return self._filter(("project_id", str(project_id)))

    # ------------------------------------------------------------------ #
    # sparse 写入（Phase 3 B2）
    # ------------------------------------------------------------------ #

    def upsert_sparse_vectors(self, chunk_ids: list[UUID], vectors: list[SparseVector]) -> None:
        """为已存在 point 部分更新 named sparse vector，保留 dense 与 payload。"""
        if len(chunk_ids) != len(vectors):
            raise ChunkIndexError("chunk_ids 与 vectors 数量不一致")
        if not chunk_ids:
            return
        self._require_sparse_schema()
        points: list[PointVectors] = []
        for cid, sv in zip(chunk_ids, vectors, strict=True):
            if sv.is_empty:
                raise ChunkIndexError("不允许写入空 sparse vector")
            points.append(
                PointVectors(
                    id=str(cid),
                    vector={SPARSE_VECTOR_NAME: self._to_qdrant_sparse(sv)},
                )
            )
        self._call(lambda: self._client.update_vectors(self._collection, points=points, wait=True))

    # ------------------------------------------------------------------ #
    # 校验 / 转换
    # ------------------------------------------------------------------ #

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

    @staticmethod
    def _to_qdrant_sparse(sv: SparseVector) -> QdrantSparseVector:
        return QdrantSparseVector(
            indices=list(sv.indices),
            values=list(sv.values),
        )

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

    def _point_to_scored_chunk(self, point: object) -> ScoredChunk:
        payload = getattr(point, "payload", None)
        if not isinstance(payload, dict):
            raise ChunkIndexError("索引 payload 损坏")
        pid = getattr(point, "id", None)
        try:
            chunk_id = pid if isinstance(pid, UUID) else UUID(str(pid))
            text = str(payload["text"])
            score = self._extract_score(point)
            return ScoredChunk(
                project_id=UUID(str(payload["project_id"])),
                document_id=UUID(str(payload["document_id"])),
                document_version_id=UUID(str(payload["document_version_id"])),
                chunk_id=chunk_id,
                chunk_index=int(payload["chunk_index"]),
                text=text,
                source_type=str(payload["source_type"]),
                char_count=int(payload["char_count"]),
                score=score,
                page_number=cast("int | None", payload.get("page_number")),
                slide_number=cast("int | None", payload.get("slide_number")),
                sheet_name=cast("str | None", payload.get("sheet_name")),
                cell_range=cast("str | None", payload.get("cell_range")),
                heading_path=tuple(cast("list[str]", payload.get("heading_path") or [])),
                source_metadata=cast("dict[str, object]", payload.get("source_metadata") or {}),
            )
        except (KeyError, ValueError, TypeError, AttributeError):
            raise ChunkIndexError("索引 payload 损坏") from None

    @staticmethod
    def _extract_score(point: object) -> float:
        score = getattr(point, "score", None)
        if isinstance(score, bool) or not isinstance(score, int | float):
            raise ChunkIndexError("搜索结果 score 缺失或非数值")
        f = float(score)
        if not math.isfinite(f):
            raise ChunkIndexError("搜索结果 score 非有限数值")
        return f

    def _call[T](self, op: Callable[[], T]) -> T:
        try:
            return op()
        except DomainError:
            raise
        except Exception:
            raise ChunkIndexError("qdrant 操作失败") from None
