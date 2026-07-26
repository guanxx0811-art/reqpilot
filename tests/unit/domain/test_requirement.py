"""Requirement 领域实体测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.domain.enums import RequirementStatus
from reqpilot.domain.requirements.entity import Requirement


class TestRequirementConstruction:
    def test_minimal_valid(self) -> None:
        req = Requirement(project_id=uuid4(), origin_key="REQ-AUTH-001")
        assert req.origin_key == "REQ-AUTH-001"
        assert req.status is RequirementStatus.DRAFT
        assert req.current_version == 1

    def test_origin_key_with_colon(self) -> None:
        req = Requirement(project_id=uuid4(), origin_key="P1:R1:auth")
        assert req.origin_key == "P1:R1:auth"

    def test_origin_key_with_hyphen(self) -> None:
        req = Requirement(project_id=uuid4(), origin_key="req-auth-001")
        assert req.origin_key == "req-auth-001"

    def test_origin_key_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="不能为空"):
            Requirement(project_id=uuid4(), origin_key="   ")

    def test_origin_key_exceeds_128_raises(self) -> None:
        with pytest.raises(ValueError, match="最大 128 chars"):
            Requirement(project_id=uuid4(), origin_key="k" * 129)

    def test_origin_key_special_chars_raises(self) -> None:
        with pytest.raises(ValueError, match="ASCII 字母"):
            Requirement(project_id=uuid4(), origin_key="req with space")

    def test_status_must_be_enum(self) -> None:
        with pytest.raises(ValueError, match="RequirementStatus"):
            Requirement(project_id=uuid4(), origin_key="K1", status="draft")  # type: ignore[arg-type]

    def test_current_version_bool_raises(self) -> None:
        with pytest.raises(ValueError, match="不允许 bool"):
            Requirement(project_id=uuid4(), origin_key="K1", current_version=True)  # type: ignore[arg-type]

    def test_current_version_less_than_1_raises(self) -> None:
        with pytest.raises(ValueError, match=">= 1"):
            Requirement(project_id=uuid4(), origin_key="K1", current_version=0)
