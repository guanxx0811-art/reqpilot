"""EditedContentSnapshot round-trip 测试。"""

from __future__ import annotations

from uuid import uuid4

from reqpilot.domain.enums import RequirementType, RiskLevel
from reqpilot.domain.requirements.entity import RequirementVersion
from reqpilot.domain.work_orders.edited_content_snapshot import EditedContentSnapshot


class TestSnapshotRoundTrip:
    """从 RequirementVersion → snapshot → dict → snapshot → RequirementVersion。"""

    def test_full_round_trip(self):
        pid = uuid4()
        rid = uuid4()
        rv_id = uuid4()
        run_id = uuid4()

        original = RequirementVersion(
            project_id=pid,
            requirement_id=rid,
            version_number=2,
            title="修改后的需求标题",
            requirement_type=RequirementType.BUSINESS_RULE,
            id=rv_id,
            review_run_id=run_id,
            description="人工修改的详细描述",
            user_role="系统管理员",
            scenario="用户登录后进行批量数据导入",
            expected_behavior="系统应在 30 秒内完成导入",
            business_rules=("BR1: 校验导入格式", "BR2: 记录操作日志"),
            acceptance_criteria=("AC1: 导入成功率 >= 99%", "AC2: 失败时有明确提示"),
            risk_level=RiskLevel.HIGH,
            confidence=0.92,
        )

        # Step 1: RequirementVersion → EditedContentSnapshot
        snapshot = EditedContentSnapshot.from_requirement_version(original)
        assert snapshot.title == "修改后的需求标题"
        assert snapshot.requirement_type == "business_rule"
        assert snapshot.risk_level == "high"
        assert snapshot.confidence == 0.92
        assert len(snapshot.business_rules) == 2
        assert len(snapshot.acceptance_criteria) == 2

        # Step 2: snapshot → dict (simulating JSONB serialization)
        d = snapshot.model_dump(exclude_none=True, mode="json")
        assert isinstance(d, dict)
        assert d["title"] == "修改后的需求标题"

        # Step 3: dict → snapshot (simulating JSONB deserialization)
        restored = EditedContentSnapshot.model_validate(d)
        assert restored.title == original.title
        assert restored.description == original.description
        assert restored.requirement_type == original.requirement_type.value
        assert restored.business_rules == list(original.business_rules)
        assert restored.acceptance_criteria == list(original.acceptance_criteria)
        assert restored.risk_level == original.risk_level.value
        assert restored.confidence == original.confidence

        # Step 4: snapshot → RequirementVersion
        restored_rv = restored.to_requirement_version(project_id=pid, requirement_id=rid)
        assert restored_rv.title == original.title
        assert restored_rv.description == original.description
        assert restored_rv.requirement_type == original.requirement_type
        assert restored_rv.user_role == original.user_role
        assert restored_rv.scenario == original.scenario
        assert restored_rv.expected_behavior == original.expected_behavior
        assert restored_rv.business_rules == original.business_rules
        assert restored_rv.acceptance_criteria == original.acceptance_criteria
        assert restored_rv.risk_level == original.risk_level
        assert restored_rv.confidence == original.confidence

    def test_round_trip_minimal(self):
        """最小字段 round-trip。"""
        pid = uuid4()
        rid = uuid4()

        original = RequirementVersion(
            project_id=pid,
            requirement_id=rid,
            version_number=1,
            title="最小需求",
            requirement_type=RequirementType.FUNCTIONAL,
        )

        snapshot = EditedContentSnapshot.from_requirement_version(original)
        d = snapshot.model_dump(exclude_none=True, mode="json")
        restored = EditedContentSnapshot.model_validate(d)
        restored_rv = restored.to_requirement_version(project_id=pid, requirement_id=rid)

        assert restored_rv.title == original.title
        assert restored_rv.requirement_type == original.requirement_type
        assert restored_rv.risk_level == original.risk_level

    def test_round_trip_with_none_fields(self):
        """含 None 字段的 round-trip。"""
        pid = uuid4()
        rid = uuid4()

        original = RequirementVersion(
            project_id=pid,
            requirement_id=rid,
            version_number=3,
            title="部分字段的需求",
            requirement_type=RequirementType.NON_FUNCTIONAL,
            description="安全性需求",
            user_role=None,
            scenario=None,
            expected_behavior=None,
            business_rules=(),
            acceptance_criteria=(),
            risk_level=RiskLevel.CRITICAL,
            confidence=None,
        )

        snapshot = EditedContentSnapshot.from_requirement_version(original)
        d = snapshot.model_dump(exclude_none=True, mode="json")
        restored = EditedContentSnapshot.model_validate(d)
        restored_rv = restored.to_requirement_version(project_id=pid, requirement_id=rid)

        assert restored_rv.title == original.title
        assert restored_rv.description == original.description
        assert restored_rv.user_role is None
        assert restored_rv.scenario is None
        assert restored_rv.risk_level == original.risk_level
        assert restored_rv.confidence is None
