"""Phase 8 Evaluation API 契约测试。"""

from __future__ import annotations

from unittest.mock import patch

from fastapi.testclient import TestClient

from apps.api.main import app

_MOCK_DATA = {
    "report_version": "1.0.0",
    "dataset_version": "1.0.0",
    "generated_at": "2026-07-28T18:31:14+00:00",
    "total_cases": 22,
    "executed_cases": 22,
    "failed_cases": 0,
    "real_model_used": False,
    "token_usage_available": False,
    "token_usage_note": "not available",
    "recommendation": "ready_for_demo",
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
            "prompt_version": "requirement_extraction_v1",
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
            "token_summary": {"total_calls": 0},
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
    "errors": [],
}


def _mock_load_baseline(data: dict | None = None):
    """替换 _load_baseline 函数，返回给定的 data 或抛出异常。"""
    from fastapi import HTTPException

    if data is None:
        raise HTTPException(status_code=503, detail="file not found")
    return data


class TestGetPhase7Baseline:
    def test_returns_baseline(self):
        with patch(
            "apps.api.routers.evaluations._load_baseline",
            return_value=_MOCK_DATA,
        ):
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get("/evaluations/phase7/baseline")
            assert response.status_code == 200
            data = response.json()
            assert data["dataset_version"] == "1.0.0"
            assert data["total_cases"] == 22
            assert data["real_model_used"] is False
            assert data["token_usage_available"] is False
            assert len(data["per_case_results"]) == 1
            assert data["recommendation"] == "ready_for_demo"

    def test_file_missing_returns_503(self):
        from fastapi import HTTPException

        def raise_503():
            raise HTTPException(status_code=503, detail="file not found")

        with patch(
            "apps.api.routers.evaluations._load_baseline",
            side_effect=raise_503,
        ):
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get("/evaluations/phase7/baseline")
            assert response.status_code == 503

    def test_missing_required_fields_returns_500(self):
        bad_data = dict(_MOCK_DATA)
        del bad_data["total_cases"]
        with patch(
            "apps.api.routers.evaluations._load_baseline",
            return_value=bad_data,
        ):
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get("/evaluations/phase7/baseline")
            assert response.status_code == 500

    def test_real_path_smoke(self):
        """使用正式 baseline 路径调用 API，确认返回 200 且数据正确。"""
        client = TestClient(app, raise_server_exceptions=False)
        response = client.get("/evaluations/phase7/baseline")
        assert response.status_code == 200
        data = response.json()
        assert data["total_cases"] == 22
        assert data["executed_cases"] == 22
        assert data["real_model_used"] is False
        assert data["token_usage_available"] is False
        am = data["aggregate_metrics"]
        assert "all_correct_rate" in am
        assert "schema_valid_rate" in am
        assert "category_match_rate" in am

    def test_real_model_used_false_preserved(self):
        data = dict(_MOCK_DATA)
        data["real_model_used"] = False
        with patch(
            "apps.api.routers.evaluations._load_baseline",
            return_value=data,
        ):
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get("/evaluations/phase7/baseline")
            assert response.status_code == 200
            assert response.json()["real_model_used"] is False
