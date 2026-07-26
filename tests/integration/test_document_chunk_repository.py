"""DocumentChunk Repository 集成测试：原子替换、排序、metadata 恢复、空列表、混入拒绝。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from reqpilot.application.ingestion.models import Chunk, make_chunk_id
from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentType, SourceKind
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.repositories.document_chunk_repository import (
    SqlAlchemyChunkRepository,
)
from reqpilot.infrastructure.database.repositories.document_repository import (
    SqlAlchemyDocumentRepository,
)
from reqpilot.infrastructure.database.repositories.document_version_repository import (
    SqlAlchemyDocumentVersionRepository,
)
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)


def _seed(db_session: object) -> tuple[Project, Document, DocumentVersion]:
    project_repo = SqlAlchemyProjectRepository(db_session)  # type: ignore[arg-type]
    doc_repo = SqlAlchemyDocumentRepository(db_session)  # type: ignore[arg-type]
    version_repo = SqlAlchemyDocumentVersionRepository(db_session)  # type: ignore[arg-type]
    p = project_repo.create(Project(name="p"))
    d = doc_repo.create(Document(project_id=p.id, title="d"))
    v = version_repo.create(
        DocumentVersion(
            project_id=p.id,
            document_id=d.id,
            document_type=DocumentType.TXT,
            source_kind=SourceKind.FILE,
            version_number=1,
            filename="a.txt",
        )
    )
    return p, d, v


def _chunk(v: DocumentVersion, index: int, text: str = "hello") -> Chunk:
    return Chunk(
        id=make_chunk_id(v.id, index),
        project_id=v.project_id,
        document_id=v.document_id,
        document_version_id=v.id,
        chunk_index=index,
        text=text,
        source_type="paragraph",
        char_count=len(text),
        source_metadata={"k": [1, 2]},
    )


def test_replace_for_version_atomic_replace(db_session: object) -> None:
    _, _, v = _seed(db_session)
    repo = SqlAlchemyChunkRepository(db_session)  # type: ignore[arg-type]
    repo.replace_for_version(v.id, [_chunk(v, 0), _chunk(v, 1)])
    assert len(repo.list_by_version(v.id)) == 2
    repo.replace_for_version(v.id, [_chunk(v, 0, "new")])
    chunks = repo.list_by_version(v.id)
    assert len(chunks) == 1
    assert chunks[0].text == "new"


def test_list_by_version_ordered_by_chunk_index(db_session: object) -> None:
    _, _, v = _seed(db_session)
    repo = SqlAlchemyChunkRepository(db_session)  # type: ignore[arg-type]
    repo.replace_for_version(v.id, [_chunk(v, 2, "c"), _chunk(v, 0, "a"), _chunk(v, 1, "b")])
    chunks = repo.list_by_version(v.id)
    assert [c.chunk_index for c in chunks] == [0, 1, 2]
    assert [c.text for c in chunks] == ["a", "b", "c"]


def test_list_recovers_uuid_heading_and_metadata(db_session: object) -> None:
    _, _, v = _seed(db_session)
    repo = SqlAlchemyChunkRepository(db_session)  # type: ignore[arg-type]
    chunk = Chunk(
        id=make_chunk_id(v.id, 0),
        project_id=v.project_id,
        document_id=v.document_id,
        document_version_id=v.id,
        chunk_index=0,
        text="hello",
        source_type="paragraph",
        char_count=5,
        heading_path=("h1", "h2"),
        source_metadata={"a": [1, 2], "b": {"c": "x"}},
    )
    repo.replace_for_version(v.id, [chunk])
    out = repo.list_by_version(v.id)[0]
    assert out.id == chunk.id
    assert isinstance(out.id, UUID)
    assert out.heading_path == ("h1", "h2")
    assert out.source_metadata["a"] == (1, 2)
    assert out.source_metadata["b"]["c"] == "x"  # type: ignore[index]


def test_delete_by_version(db_session: object) -> None:
    _, _, v = _seed(db_session)
    repo = SqlAlchemyChunkRepository(db_session)  # type: ignore[arg-type]
    repo.replace_for_version(v.id, [_chunk(v, 0), _chunk(v, 1)])
    repo.delete_by_version(v.id)
    assert repo.list_by_version(v.id) == []


def test_replace_empty_list_clears_old(db_session: object) -> None:
    _, _, v = _seed(db_session)
    repo = SqlAlchemyChunkRepository(db_session)  # type: ignore[arg-type]
    repo.replace_for_version(v.id, [_chunk(v, 0), _chunk(v, 1)])
    assert len(repo.list_by_version(v.id)) == 2
    repo.replace_for_version(v.id, [])
    assert repo.list_by_version(v.id) == []


def test_rejects_mixed_version_chunks_no_partial_write(db_session: object) -> None:
    _, _, v = _seed(db_session)
    repo = SqlAlchemyChunkRepository(db_session)  # type: ignore[arg-type]
    repo.replace_for_version(v.id, [_chunk(v, 0), _chunk(v, 1)])
    other_vid = uuid4()
    mixed = [
        _chunk(v, 0, "x"),
        Chunk(
            id=make_chunk_id(other_vid, 0),
            project_id=v.project_id,
            document_id=v.document_id,
            document_version_id=other_vid,
            chunk_index=0,
            text="y",
            source_type="paragraph",
            char_count=1,
        ),
    ]
    with pytest.raises(ValueError):
        repo.replace_for_version(v.id, mixed)
    remaining = repo.list_by_version(v.id)
    assert {c.chunk_index for c in remaining} == {0, 1}
