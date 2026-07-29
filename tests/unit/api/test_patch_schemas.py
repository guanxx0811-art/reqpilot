"""PATCH Schema 的 omitted/null 字段语义测试，不连接数据库。"""

from __future__ import annotations

import pytest

from apps.api.schemas.document import DocumentUpdate
from apps.api.schemas.project import ProjectCreate, ProjectUpdate


def test_project_update_omitted_fields_not_in_fields_set() -> None:
    payload = ProjectUpdate()
    assert payload.model_fields_set == set()
    assert payload.name is None
    assert payload.description is None
    assert payload.goal is None
    assert payload.tags is None
    assert payload.status is None


def test_project_update_explicit_null_description_in_fields_set() -> None:
    payload = ProjectUpdate.model_validate({"description": None})
    assert "description" in payload.model_fields_set
    assert payload.description is None


def test_project_update_explicit_null_name_in_fields_set() -> None:
    payload = ProjectUpdate.model_validate({"name": None})
    assert "name" in payload.model_fields_set
    assert payload.name is None


def test_project_update_blank_description_normalized_to_none() -> None:
    payload = ProjectUpdate.model_validate({"description": "   "})
    assert "description" in payload.model_fields_set
    assert payload.description is None


def test_project_update_name_trimmed() -> None:
    payload = ProjectUpdate.model_validate({"name": "  new  "})
    assert payload.name == "new"


def test_project_update_blank_name_rejected() -> None:
    with pytest.raises(ValueError):
        ProjectUpdate.model_validate({"name": "   "})


def test_project_update_partial_only_provided_in_fields_set() -> None:
    payload = ProjectUpdate.model_validate({"status": "archived"})
    assert payload.model_fields_set == {"status"}
    assert "name" not in payload.model_fields_set
    assert "description" not in payload.model_fields_set


def test_project_update_goal_trimmed() -> None:
    payload = ProjectUpdate.model_validate({"goal": "  achieve  "})
    assert payload.goal == "achieve"


def test_project_update_goal_null_allowed() -> None:
    payload = ProjectUpdate.model_validate({"goal": None})
    assert "goal" in payload.model_fields_set
    assert payload.goal is None


def test_project_update_tags_trimmed_and_deduped() -> None:
    payload = ProjectUpdate.model_validate({"tags": ["  a  ", "b", "  a ", ""]})
    assert payload.tags == ["a", "b"]


def test_project_update_tags_null_allowed() -> None:
    payload = ProjectUpdate.model_validate({"tags": []})
    assert payload.tags == []


def test_project_update_status_planning_allowed() -> None:
    payload = ProjectUpdate.model_validate({"status": "planning"})
    assert payload.status == "planning"


def test_project_update_status_completed_allowed() -> None:
    payload = ProjectUpdate.model_validate({"status": "completed"})
    assert payload.status == "completed"


def test_project_update_status_invalid_rejected() -> None:
    with pytest.raises(ValueError):
        ProjectUpdate.model_validate({"status": "deleted"})


def test_project_create_status_valid() -> None:
    """ProjectCreate 接受 planning / active / completed。"""
    for s in ("planning", "active", "completed"):
        payload = ProjectCreate.model_validate({"name": "p", "status": s})
        assert payload.status == s


def test_project_create_status_none_defaults() -> None:
    """ProjectCreate 未提供 status → None（保持向后兼容）。"""
    payload = ProjectCreate.model_validate({"name": "p"})
    assert payload.status is None


def test_project_create_status_archived_rejected() -> None:
    """ProjectCreate 拒绝 archived。"""
    with pytest.raises(ValueError):
        ProjectCreate.model_validate({"name": "p", "status": "archived"})


def test_document_update_omitted_fields_not_in_fields_set() -> None:
    payload = DocumentUpdate()
    assert payload.model_fields_set == set()


def test_document_update_explicit_null_description_in_fields_set() -> None:
    payload = DocumentUpdate.model_validate({"description": None})
    assert "description" in payload.model_fields_set
    assert payload.description is None


def test_document_update_blank_description_normalized_to_none() -> None:
    payload = DocumentUpdate.model_validate({"description": "   "})
    assert "description" in payload.model_fields_set
    assert payload.description is None


def test_document_update_title_trimmed() -> None:
    payload = DocumentUpdate.model_validate({"title": "  new  "})
    assert payload.title == "new"


def test_document_update_partial_only_provided_in_fields_set() -> None:
    payload = DocumentUpdate.model_validate({"title": "new"})
    assert payload.model_fields_set == {"title"}
    assert "description" not in payload.model_fields_set
    assert "status" not in payload.model_fields_set
