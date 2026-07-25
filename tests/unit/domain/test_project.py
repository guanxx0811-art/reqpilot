"""Project Entity 单元测试。"""

from __future__ import annotations

import pytest

from reqpilot.domain.enums import ProjectStatus
from reqpilot.domain.projects.entity import Project


def test_project_create_minimal() -> None:
    p = Project(name="demo")
    assert p.name == "demo"
    assert p.status is ProjectStatus.ACTIVE
    assert p.description is None
    assert p.deleted_at is None


def test_project_name_trimmed() -> None:
    p = Project(name="  demo  ")
    assert p.name == "demo"


def test_project_name_empty_rejected() -> None:
    with pytest.raises(ValueError):
        Project(name="")
    with pytest.raises(ValueError):
        Project(name="   ")


def test_project_description_trimmed_to_none() -> None:
    p = Project(name="demo", description="   ")
    assert p.description is None


def test_project_update_name() -> None:
    p = Project(name="demo", description="desc")
    p.update(name="  new  ")
    assert p.name == "new"
    assert p.description == "desc"


def test_project_update_name_empty_rejected() -> None:
    p = Project(name="demo")
    with pytest.raises(ValueError):
        p.update(name="")
    with pytest.raises(ValueError):
        p.update(name="   ")


def test_project_update_description_to_none_explicit() -> None:
    p = Project(name="demo", description="desc")
    p.update(description=None)
    assert p.description is None


def test_project_update_description_blank_to_none() -> None:
    p = Project(name="demo", description="desc")
    p.update(description="   ")
    assert p.description is None


def test_project_update_description_omitted_keeps_value() -> None:
    p = Project(name="demo", description="desc")
    p.update(name="new")
    assert p.description == "desc"


def test_project_update_status() -> None:
    p = Project(name="demo")
    p.update(status=ProjectStatus.ARCHIVED)
    assert p.status is ProjectStatus.ARCHIVED


def test_project_update_all_omitted_keeps_values() -> None:
    p = Project(name="demo", description="desc", status=ProjectStatus.ACTIVE)
    p.update()
    assert p.name == "demo"
    assert p.description == "desc"
    assert p.status is ProjectStatus.ACTIVE
