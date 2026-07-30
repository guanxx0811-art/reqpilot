"""Phase 10A-2 前端 import 契约测试——确保 Streamlit 页面导入全部可用。"""

from __future__ import annotations

import importlib.util as iu


class TestApiClientImports:
    def test_import_ai_review_detail(self) -> None:
        from apps.web.api_client import AIReviewDetail

        assert AIReviewDetail is not None
        assert hasattr(AIReviewDetail, "from_response")

    def test_import_ai_review_info(self) -> None:
        from apps.web.api_client import AIReviewInfo

        assert AIReviewInfo is not None

    def test_import_ai_review_start_info(self) -> None:
        from apps.web.api_client import AIReviewStartInfo

        assert AIReviewStartInfo is not None

    def test_import_all_work_order_detail_deps(self) -> None:
        from apps.web.api_client import (
            AIReviewDetail,
            AIReviewInfo,
            ConnectionError,
            ReqPilotApiClient,
            WorkOrderInfo,
        )

        assert all(
            [
                AIReviewDetail,
                AIReviewInfo,
                ConnectionError,
                ReqPilotApiClient,
                WorkOrderInfo,
            ]
        )

    def test_import_all_work_order_list_deps(self) -> None:
        from apps.web.api_client import (
            ConnectionError,
            ReqPilotApiClient,
            WorkOrderFamilyGroup,
            WorkOrderInfo,
        )

        assert all([ConnectionError, ReqPilotApiClient, WorkOrderFamilyGroup, WorkOrderInfo])

    def test_import_all_work_order_create_deps(self) -> None:
        from apps.web.api_client import ApiError, ConnectionError, ReqPilotApiClient

        assert all([ApiError, ConnectionError, ReqPilotApiClient])


class TestPageModuleImports:
    def test_work_order_detail_module_loadable(self) -> None:
        spec = iu.spec_from_file_location("wo_detail", "apps/web/pages/work_order_detail.py")
        assert spec is not None
        mod = iu.module_from_spec(spec)
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        assert hasattr(mod, "run")

    def test_work_order_list_module_loadable(self) -> None:
        spec = iu.spec_from_file_location("wo_list", "apps/web/pages/work_order_list.py")
        assert spec is not None
        mod = iu.module_from_spec(spec)
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        assert hasattr(mod, "run")

    def test_work_order_create_module_loadable(self) -> None:
        spec = iu.spec_from_file_location("wo_create", "apps/web/pages/work_order_create.py")
        assert spec is not None
        mod = iu.module_from_spec(spec)
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        assert hasattr(mod, "run")


class TestEvidenceDto:
    def test_ai_review_detail_parse_with_evidence(self) -> None:
        """确保 AIReviewDetail 能解析含 evidence 字段的 API response。"""
        from apps.web.api_client import AIReviewDetail

        data = {
            "review_run_id": "00000000-0000-0000-0000-000000000001",
            "status": "completed",
            "workflow_execution_id": None,
            "workflow_status": None,
            "review_goal": "test",
            "created_at": "2026-07-30T00:00:00",
            "completed_at": None,
            "source_document_versions": [],
            "requirements": [
                {
                    "requirement_id": "00000000-0000-0000-0000-000000000002",
                    "origin_key": "R001",
                    "title": "Test",
                    "description": None,
                    "requirement_type": "functional",
                    "user_role": None,
                    "scenario": None,
                    "expected_behavior": None,
                    "business_rules": [],
                    "acceptance_criteria": [],
                    "risk_level": "low",
                    "confidence": None,
                    "status": "draft",
                    "evidence": [
                        {
                            "evidence_id": "00000000-0000-0000-0000-000000000003",
                            "document_id": "00000000-0000-0000-0000-000000000004",
                            "document_version_id": "00000000-0000-0000-0000-000000000005",
                            "text_snippet": "需求文档第2.1节",
                            "reference": "E1",
                            "relation": "supports",
                        }
                    ],
                }
            ],
        }
        result = AIReviewDetail.from_response(data)
        assert len(result.requirements) == 1
        req = result.requirements[0]
        assert isinstance(req, dict)
        evidence = req.get("evidence")
        assert isinstance(evidence, list)
        assert len(evidence) == 1
        ev = evidence[0]
        assert isinstance(ev, dict)
        assert ev["text_snippet"] == "需求文档第2.1节"
        assert ev["reference"] == "E1"

    def test_ai_review_detail_without_evidence(self) -> None:
        """确保 AIReviewDetail 能解析无 evidence 的 API response。"""
        from apps.web.api_client import AIReviewDetail

        data = {
            "review_run_id": "00000000-0000-0000-0000-000000000001",
            "status": "completed",
            "workflow_execution_id": None,
            "workflow_status": None,
            "review_goal": None,
            "created_at": "2026-07-30T00:00:00",
            "completed_at": None,
            "source_document_versions": [],
            "requirements": [
                {
                    "requirement_id": "00000000-0000-0000-0000-000000000002",
                    "origin_key": "R001",
                    "title": "Test",
                    "description": None,
                    "requirement_type": "functional",
                    "user_role": None,
                    "scenario": None,
                    "expected_behavior": None,
                    "business_rules": [],
                    "acceptance_criteria": [],
                    "risk_level": "low",
                    "confidence": None,
                    "status": "draft",
                    "evidence": [],
                }
            ],
        }
        result = AIReviewDetail.from_response(data)
        req = result.requirements[0]
        assert isinstance(req, dict)
        evidence = req.get("evidence")
        assert isinstance(evidence, list)
        assert len(evidence) == 0
