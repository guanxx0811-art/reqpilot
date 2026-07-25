"""DocumentVersion Entity 单元测试。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.enums import DocumentType, ParseStatus, SourceKind


def _ids() -> tuple[UUID, UUID]:
    return uuid4(), uuid4()


def test_version_file_ok() -> None:
    project_id, document_id = _ids()
    v = DocumentVersion(
        project_id=project_id,
        document_id=document_id,
        document_type=DocumentType.PDF,
        source_kind=SourceKind.FILE,
        version_number=1,
        filename="a.pdf",
    )
    assert v.version_number == 1
    assert v.filename == "a.pdf"
    assert v.parse_status is ParseStatus.PENDING


def test_version_pasted_ok() -> None:
    project_id, document_id = _ids()
    v = DocumentVersion(
        project_id=project_id,
        document_id=document_id,
        document_type=DocumentType.PASTED,
        source_kind=SourceKind.PASTED_TEXT,
        version_number=1,
    )
    assert v.filename is None


def test_version_number_must_be_positive() -> None:
    project_id, document_id = _ids()
    with pytest.raises(ValueError):
        DocumentVersion(
            project_id=project_id,
            document_id=document_id,
            document_type=DocumentType.PDF,
            source_kind=SourceKind.FILE,
            version_number=0,
            filename="a.pdf",
        )


def test_version_pasted_text_requires_pasted_type() -> None:
    project_id, document_id = _ids()
    with pytest.raises(ValueError):
        DocumentVersion(
            project_id=project_id,
            document_id=document_id,
            document_type=DocumentType.PDF,
            source_kind=SourceKind.PASTED_TEXT,
            version_number=1,
        )


def test_version_file_requires_non_pasted_type() -> None:
    project_id, document_id = _ids()
    with pytest.raises(ValueError):
        DocumentVersion(
            project_id=project_id,
            document_id=document_id,
            document_type=DocumentType.PASTED,
            source_kind=SourceKind.FILE,
            version_number=1,
            filename="a.pdf",
        )


def test_version_file_requires_filename() -> None:
    project_id, document_id = _ids()
    with pytest.raises(ValueError):
        DocumentVersion(
            project_id=project_id,
            document_id=document_id,
            document_type=DocumentType.PDF,
            source_kind=SourceKind.FILE,
            version_number=1,
            filename=None,
        )


def test_version_file_rejects_blank_filename() -> None:
    project_id, document_id = _ids()
    with pytest.raises(ValueError):
        DocumentVersion(
            project_id=project_id,
            document_id=document_id,
            document_type=DocumentType.PDF,
            source_kind=SourceKind.FILE,
            version_number=1,
            filename="   ",
        )
