"""Phase 8 Web API Client DTO 契约测试。"""

from __future__ import annotations

from uuid import UUID

import httpx
import pytest

from apps.web.api_client import (
    ReqPilotApiClient,
    UnexpectedResponse,
)

_PID = UUID("00000000-0000-0000-0000-000000000001")
_RID = UUID("00000000-0000-0000-0000-0000000000a1")


def _client(handler) -> ReqPilotApiClient:
    return ReqPilotApiClient(transport=httpx.MockTransport(handler), base_url="http://test")


def _json(status: int, body: object) -> httpx.Response:
    return httpx.Response(status, json=body, headers={"content-type": "application/json"})


# ── Requirement Summary ──


def _req_summary(**kw) -> dict:
    return {
        "id": kw.get("id", str(_RID)),
        "project_id": kw.get("project_id", str(_PID)),
        "origin_key": kw.get("origin_key", "REQ-001"),
        "status": kw.get("status", "draft"),
        "requirement_type": kw.get("requirement_type", "functional"),
        "title": kw.get("title", "用户登录"),
        "risk_level": kw.get("risk_level", "medium"),
        "current_version": kw.get("current_version", 1),
        "created_at": kw.get("created_at", "2026-07-29T00:00:00Z"),
    }


class TestRequirementSummaryDTO:
    def test_valid_response(self):
        client = _client(lambda req: _json(200, [_req_summary()]))
        items = client.list_requirements(_PID)
        assert len(items) == 1
        assert items[0].id == _RID
        assert items[0].title == "用户登录"
        assert items[0].requirement_type == "functional"

    def test_malformed_bool_for_version(self):
        body = _req_summary()
        body["current_version"] = True
        client = _client(lambda req: _json(200, [body]))
        with pytest.raises(UnexpectedResponse):
            client.list_requirements(_PID)

    def test_empty_list(self):
        client = _client(lambda req: _json(200, []))
        items = client.list_requirements(_PID)
        assert items == []


# ── Requirement Detail ──


def _req_detail(**kw) -> dict:
    return {
        "id": kw.get("id", str(_RID)),
        "project_id": kw.get("project_id", str(_PID)),
        "origin_key": kw.get("origin_key", "REQ-001"),
        "status": kw.get("status", "draft"),
        "current_version": kw.get("current_version", 1),
        "created_at": kw.get("created_at", "2026-07-29T00:00:00Z"),
        "title": kw.get("title", "用户登录"),
        "description": kw.get("description", "用户使用密码登录"),
        "requirement_type": kw.get("requirement_type", "functional"),
        "user_role": kw.get("user_role", None),
        "scenario": kw.get("scenario", None),
        "expected_behavior": kw.get("expected_behavior", None),
        "business_rules": kw.get("business_rules", []),
        "acceptance_criteria": kw.get("acceptance_criteria", []),
        "risk_level": kw.get("risk_level", "medium"),
        "confidence": kw.get("confidence", 0.85),
        "evidence": kw.get("evidence", []),
        "issues": kw.get("issues", []),
        "analysis_decisions": kw.get("analysis_decisions", []),
        "action_items": kw.get("action_items", []),
    }


class TestRequirementDetailDTO:
    def test_valid_response(self):
        client = _client(lambda req: _json(200, _req_detail()))
        detail = client.get_requirement(_PID, _RID)
        assert detail.id == _RID
        assert detail.title == "用户登录"
        assert detail.confidence == 0.85
        assert detail.evidence == ()
        assert detail.issues == ()

    def test_malformed_missing_issues(self):
        body = _req_detail()
        del body["issues"]
        client = _client(lambda req: _json(200, body))
        with pytest.raises(UnexpectedResponse):
            client.get_requirement(_PID, _RID)


# ── Evaluation Baseline ──


def _baseline(**kw) -> dict:
    return {
        "report_version": kw.get("report_version", "1.0.0"),
        "dataset_version": kw.get("dataset_version", "1.0.0"),
        "generated_at": kw.get("generated_at", "2026-07-28T18:31:14+00:00"),
        "total_cases": kw.get("total_cases", 22),
        "executed_cases": kw.get("executed_cases", 22),
        "failed_cases": kw.get("failed_cases", 0),
        "real_model_used": kw.get("real_model_used", False),
        "token_usage_available": kw.get("token_usage_available", False),
        "token_usage_note": kw.get("token_usage_note", "not available"),
        "recommendation": kw.get("recommendation", "ready_for_demo"),
        "aggregate_metrics": {
            "all_correct_rate": 0.9,
            "avg_citation_completeness": 0.95,
            "avg_field_completeness": 0.95,
            "category_match_rate": 0.95,
            "human_decision_match_rate": 1.0,
            "schema_valid_rate": 0.95,
        },
        "configurations": [
            {
                "model_role": "standard",
                "prompt_version": "v1",
                "evidence_max_items": 10,
                "evidence_max_chars": 4000,
                "successful_cases": 22,
                "failed_cases": 0,
                "latency_total_ms": 0.0,
                "aggregate_metrics": {
                    "all_correct_rate": 0.9,
                    "avg_citation_completeness": 0.95,
                    "avg_field_completeness": 0.95,
                    "category_match_rate": 0.95,
                    "human_decision_match_rate": 1.0,
                    "schema_valid_rate": 0.95,
                },
            }
        ],
        "per_case_results": [
            {
                "case_id": "p7-01",
                "details": {"prediction_source": "deterministic"},
                "metrics": {
                    "schema_valid": True,
                    "citation_completeness": 1.0,
                    "category_match": True,
                    "required_field_completeness": 1.0,
                    "human_decision_match": True,
                    "all_correct": True,
                },
            }
        ],
        "errors": kw.get("errors", []),
    }


class TestEvaluationBaselineDTO:
    def test_valid_response(self):
        client = _client(lambda req: _json(200, _baseline()))
        baseline = client.get_phase7_baseline()
        assert baseline.dataset_version == "1.0.0"
        assert baseline.total_cases == 22
        assert baseline.real_model_used is False
        assert baseline.token_usage_available is False
        assert baseline.recommendation == "ready_for_demo"
        assert len(baseline.configurations) == 1
        assert len(baseline.per_case_results) == 1

    def test_malformed_missing_configurations(self):
        body = _baseline()
        del body["configurations"]
        client = _client(lambda req: _json(200, body))
        with pytest.raises(UnexpectedResponse):
            client.get_phase7_baseline()

    def test_human_decision_match_null(self):
        body = _baseline()
        body["per_case_results"][0]["metrics"]["human_decision_match"] = None
        client = _client(lambda req: _json(200, body))
        baseline = client.get_phase7_baseline()
        assert baseline.per_case_results[0].human_decision_match is None

    def test_structured_errors_non_empty(self):
        body = _baseline()
        body["errors"] = [{"case_id": "p7-err", "error": "something wrong"}]
        client = _client(lambda req: _json(200, body))
        baseline = client.get_phase7_baseline()
        assert len(baseline.errors) == 1
        assert baseline.errors[0].case_id == "p7-err"
        assert baseline.errors[0].error == "something wrong"

    def test_malformed_error_element_rejected(self):
        body = _baseline()
        body["errors"] = ["not a dict"]
        client = _client(lambda req: _json(200, body))
        with pytest.raises(UnexpectedResponse):
            client.get_phase7_baseline()
