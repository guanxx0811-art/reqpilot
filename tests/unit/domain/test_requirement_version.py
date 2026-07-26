"""RequirementVersion 领域实体测试。"""

from __future__ import annotations

import math
from uuid import uuid4

import pytest

from reqpilot.domain.enums import RequirementType, RiskLevel
from reqpilot.domain.requirements.entity import RequirementVersion


class TestRequirementVersionConstruction:
    def test_minimal_valid(self) -> None:
        rv = RequirementVersion(
            project_id=uuid4(),
            requirement_id=uuid4(),
            version_number=1,
            title="用户登录",
            requirement_type=RequirementType.FUNCTIONAL,
        )
        assert rv.title == "用户登录"
        assert rv.version_number == 1
        assert rv.business_rules == ()
        assert rv.acceptance_criteria == ()
        assert rv.risk_level is RiskLevel.MEDIUM
        assert rv.confidence is None

    def test_full_snapshot(self) -> None:
        rv = RequirementVersion(
            project_id=uuid4(),
            requirement_id=uuid4(),
            version_number=1,
            title="用户登录",
            requirement_type=RequirementType.FUNCTIONAL,
            description="支持邮箱和手机号登录",
            user_role="普通用户",
            scenario="用户打开登录页面",
            expected_behavior="用户输入凭据后成功登录",
            business_rules=("密码至少8位", "连续失败3次锁定"),
            acceptance_criteria=("输入正确凭据可登录", "错误凭据显示提示"),
            risk_level=RiskLevel.HIGH,
            confidence=0.95,
        )
        assert len(rv.business_rules) == 2
        assert len(rv.acceptance_criteria) == 2
        assert rv.confidence == 0.95

    def test_version_number_bool_raises(self) -> None:
        with pytest.raises(ValueError, match="不允许 bool"):
            RequirementVersion(
                project_id=uuid4(),
                requirement_id=uuid4(),
                version_number=True,  # type: ignore[arg-type]
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )

    def test_version_number_less_than_1_raises(self) -> None:
        with pytest.raises(ValueError, match=">= 1"):
            RequirementVersion(
                project_id=uuid4(),
                requirement_id=uuid4(),
                version_number=0,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )

    def test_title_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="不能为空白"):
            RequirementVersion(
                project_id=uuid4(),
                requirement_id=uuid4(),
                version_number=1,
                title="   ",
                requirement_type=RequirementType.FUNCTIONAL,
            )

    def test_title_strip(self) -> None:
        rv = RequirementVersion(
            project_id=uuid4(),
            requirement_id=uuid4(),
            version_number=1,
            title="  用户登录  ",
            requirement_type=RequirementType.FUNCTIONAL,
        )
        assert rv.title == "用户登录"

    def test_title_exceeds_200_raises(self) -> None:
        with pytest.raises(ValueError, match="最大 200 chars"):
            RequirementVersion(
                project_id=uuid4(),
                requirement_id=uuid4(),
                version_number=1,
                title="a" * 201,
                requirement_type=RequirementType.FUNCTIONAL,
            )

    def test_description_max_4000(self) -> None:
        rv = RequirementVersion(
            project_id=uuid4(),
            requirement_id=uuid4(),
            version_number=1,
            title="T",
            requirement_type=RequirementType.FUNCTIONAL,
            description="d" * 4000,
        )
        assert len(rv.description) == 4000  # type: ignore[arg-type]

    def test_description_exceeds_4000_raises(self) -> None:
        with pytest.raises(ValueError, match="最大 4000 chars"):
            RequirementVersion(
                project_id=uuid4(),
                requirement_id=uuid4(),
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
                description="d" * 4001,
            )

    def test_business_rules_duplicate_raises(self) -> None:
        with pytest.raises(ValueError, match="不允许重复项"):
            RequirementVersion(
                project_id=uuid4(),
                requirement_id=uuid4(),
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
                business_rules=("rule1", "rule1"),
            )

    def test_business_rules_max_50(self) -> None:
        rules = tuple(f"rule{i}" for i in range(50))
        rv = RequirementVersion(
            project_id=uuid4(),
            requirement_id=uuid4(),
            version_number=1,
            title="T",
            requirement_type=RequirementType.FUNCTIONAL,
            business_rules=rules,
        )
        assert len(rv.business_rules) == 50

    def test_business_rules_exceeds_50_raises(self) -> None:
        with pytest.raises(ValueError, match="最多 50 项"):
            RequirementVersion(
                project_id=uuid4(),
                requirement_id=uuid4(),
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
                business_rules=tuple(f"rule{i}" for i in range(51)),
            )

    def test_confidence_bool_raises(self) -> None:
        with pytest.raises(ValueError, match="不允许 bool"):
            RequirementVersion(
                project_id=uuid4(),
                requirement_id=uuid4(),
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
                confidence=True,  # type: ignore[arg-type]
            )

    def test_confidence_nan_raises(self) -> None:
        with pytest.raises(ValueError, match="有限数值"):
            RequirementVersion(
                project_id=uuid4(),
                requirement_id=uuid4(),
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
                confidence=math.nan,
            )

    def test_confidence_out_of_range_raises(self) -> None:
        with pytest.raises(ValueError, match="0.0-1.0"):
            RequirementVersion(
                project_id=uuid4(),
                requirement_id=uuid4(),
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
                confidence=1.5,
            )
        with pytest.raises(ValueError, match="0.0-1.0"):
            RequirementVersion(
                project_id=uuid4(),
                requirement_id=uuid4(),
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
                confidence=-0.1,
            )

    def test_frozen_immutable(self) -> None:
        rv = RequirementVersion(
            project_id=uuid4(),
            requirement_id=uuid4(),
            version_number=1,
            title="T",
            requirement_type=RequirementType.FUNCTIONAL,
        )
        with pytest.raises(Exception):  # noqa: B017
            rv.title = "new title"  # type: ignore[misc]
