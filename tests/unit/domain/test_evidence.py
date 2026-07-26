"""Evidence 领域实体测试。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.domain.enums import EvidenceRelation
from reqpilot.domain.evidence.entity import Evidence, RequirementVersionEvidence


class TestEvidenceConstruction:
    def test_minimal_valid(self) -> None:
        ev = Evidence(
            project_id=uuid4(),
            review_run_id=uuid4(),
            document_id=uuid4(),
            document_version_id=uuid4(),
            chunk_id=uuid4(),
            chunk_index=0,
            text_snapshot="用户必须支持邮箱登录",
            reference_snapshot="auth_spec.pdf · v1 · page:3",
            source_type="pdf",
        )
        assert ev.text_snapshot == "用户必须支持邮箱登录"
        assert ev.chunk_index == 0
        assert ev.page_number is None

    def test_text_snapshot_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="不能为空白"):
            Evidence(
                project_id=uuid4(),
                review_run_id=uuid4(),
                document_id=uuid4(),
                document_version_id=uuid4(),
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="   ",
                reference_snapshot="ref",
                source_type="pdf",
            )

    def test_reference_snapshot_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="不能为空白"):
            Evidence(
                project_id=uuid4(),
                review_run_id=uuid4(),
                document_id=uuid4(),
                document_version_id=uuid4(),
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="text",
                reference_snapshot="   ",
                source_type="pdf",
            )

    def test_chunk_index_bool_raises(self) -> None:
        with pytest.raises(ValueError, match="不允许 bool"):
            Evidence(
                project_id=uuid4(),
                review_run_id=uuid4(),
                document_id=uuid4(),
                document_version_id=uuid4(),
                chunk_id=uuid4(),
                chunk_index=True,  # type: ignore[arg-type]
                text_snapshot="text",
                reference_snapshot="ref",
                source_type="pdf",
            )

    def test_chunk_index_negative_raises(self) -> None:
        with pytest.raises(ValueError, match=">= 0"):
            Evidence(
                project_id=uuid4(),
                review_run_id=uuid4(),
                document_id=uuid4(),
                document_version_id=uuid4(),
                chunk_id=uuid4(),
                chunk_index=-1,
                text_snapshot="text",
                reference_snapshot="ref",
                source_type="pdf",
            )

    def test_page_number_zero_or_negative_raises(self) -> None:
        with pytest.raises(ValueError, match="> 0"):
            Evidence(
                project_id=uuid4(),
                review_run_id=uuid4(),
                document_id=uuid4(),
                document_version_id=uuid4(),
                chunk_id=uuid4(),
                chunk_index=0,
                text_snapshot="text",
                reference_snapshot="ref",
                source_type="pdf",
                page_number=0,
            )

    def test_with_location(self) -> None:
        ev = Evidence(
            project_id=uuid4(),
            review_run_id=uuid4(),
            document_id=uuid4(),
            document_version_id=uuid4(),
            chunk_id=uuid4(),
            chunk_index=3,
            text_snapshot="text",
            reference_snapshot="ref",
            source_type="pptx",
            slide_number=5,
            heading_path=("Introduction", "Overview"),
        )
        assert ev.slide_number == 5
        assert ev.heading_path == ("Introduction", "Overview")

    def test_frozen_immutable(self) -> None:
        ev = Evidence(
            project_id=uuid4(),
            review_run_id=uuid4(),
            document_id=uuid4(),
            document_version_id=uuid4(),
            chunk_id=uuid4(),
            chunk_index=0,
            text_snapshot="text",
            reference_snapshot="ref",
            source_type="pdf",
        )
        with pytest.raises(Exception):  # noqa: B017
            ev.text_snapshot = "new"  # type: ignore[misc]


class TestRequirementVersionEvidence:
    def test_valid(self) -> None:
        link = RequirementVersionEvidence(
            project_id=uuid4(),
            requirement_version_id=uuid4(),
            evidence_id=uuid4(),
            relation=EvidenceRelation.SUPPORTS,
        )
        assert link.relation is EvidenceRelation.SUPPORTS

    def test_relation_must_be_enum(self) -> None:
        with pytest.raises(ValueError, match="EvidenceRelation"):
            RequirementVersionEvidence(
                project_id=uuid4(),
                requirement_version_id=uuid4(),
                evidence_id=uuid4(),
                relation="supports",  # type: ignore[arg-type]
            )

    def test_frozen_immutable(self) -> None:
        link = RequirementVersionEvidence(
            project_id=uuid4(),
            requirement_version_id=uuid4(),
            evidence_id=uuid4(),
            relation=EvidenceRelation.SUPPORTS,
        )
        with pytest.raises(Exception):  # noqa: B017
            link.relation = EvidenceRelation.REFUTES  # type: ignore[misc]
