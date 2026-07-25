"""Document Entity 单元测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.domain.documents.entity import Document
from reqpilot.domain.enums import DocumentStatus


def test_document_create_minimal() -> None:
    d = Document(project_id=uuid4(), title="demo")
    assert d.title == "demo"
    assert d.status is DocumentStatus.ACTIVE
    assert d.description is None


def test_document_title_trimmed() -> None:
    d = Document(project_id=uuid4(), title="  demo  ")
    assert d.title == "demo"


def test_document_title_empty_rejected() -> None:
    with pytest.raises(ValueError):
        Document(project_id=uuid4(), title="")
    with pytest.raises(ValueError):
        Document(project_id=uuid4(), title="   ")


def test_document_update_title() -> None:
    d = Document(project_id=uuid4(), title="demo", description="desc")
    d.update(title="  new  ")
    assert d.title == "new"
    assert d.description == "desc"


def test_document_update_title_empty_rejected() -> None:
    d = Document(project_id=uuid4(), title="demo")
    with pytest.raises(ValueError):
        d.update(title="")
    with pytest.raises(ValueError):
        d.update(title="   ")


def test_document_update_description_to_none_explicit() -> None:
    d = Document(project_id=uuid4(), title="demo", description="desc")
    d.update(description=None)
    assert d.description is None


def test_document_update_description_blank_to_none() -> None:
    d = Document(project_id=uuid4(), title="demo", description="desc")
    d.update(description="   ")
    assert d.description is None


def test_document_update_description_omitted_keeps_value() -> None:
    d = Document(project_id=uuid4(), title="demo", description="desc")
    d.update(title="new")
    assert d.description == "desc"


def test_document_update_status() -> None:
    d = Document(project_id=uuid4(), title="demo")
    d.update(status=DocumentStatus.ARCHIVED)
    assert d.status is DocumentStatus.ARCHIVED


def test_document_update_all_omitted_keeps_values() -> None:
    d = Document(project_id=uuid4(), title="demo", description="desc")
    d.update()
    assert d.title == "demo"
    assert d.description == "desc"
    assert d.status is DocumentStatus.ACTIVE
