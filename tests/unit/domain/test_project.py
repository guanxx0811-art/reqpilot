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
    assert p.goal is None
    assert p.tags == []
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


def test_project_goal_trimmed_to_none() -> None:
    p = Project(name="demo", goal="   ")
    assert p.goal is None


def test_project_tags_trimmed_and_deduped() -> None:
    p = Project(name="demo", tags=["  a  ", "b", "  a ", ""])
    assert p.tags == ["a", "b"]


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


def test_project_update_goal() -> None:
    p = Project(name="demo")
    p.update(goal="  achieve  ")
    assert p.goal == "achieve"


def test_project_update_goal_null_clears() -> None:
    p = Project(name="demo", goal="orig")
    p.update(goal=None)
    assert p.goal is None


def test_project_update_tags() -> None:
    p = Project(name="demo")
    p.update(tags=["  x  ", "y", "  x "])
    assert p.tags == ["x", "y"]


def test_project_update_status() -> None:
    p = Project(name="demo")
    p.update(status=ProjectStatus.ARCHIVED)
    assert p.status is ProjectStatus.ARCHIVED


def test_project_update_status_planning() -> None:
    p = Project(name="demo")
    p.update(status=ProjectStatus.PLANNING)
    assert p.status is ProjectStatus.PLANNING


def test_project_update_status_completed() -> None:
    p = Project(name="demo")
    p.update(status=ProjectStatus.COMPLETED)
    assert p.status is ProjectStatus.COMPLETED


def test_project_update_all_omitted_keeps_values() -> None:
    p = Project(name="demo", description="desc", goal="g", tags=["a"], status=ProjectStatus.ACTIVE)
    p.update()
    assert p.name == "demo"
    assert p.description == "desc"
    assert p.goal == "g"
    assert p.tags == ["a"]
    assert p.status is ProjectStatus.ACTIVE
