"""Phase 7 Manual Score 导入测试。"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest


def _write_scores_file(scores: list[dict]) -> str:
    f = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8")
    json.dump(scores, f)
    f.close()
    return f.name


class TestManualScoreImport:
    def test_load_valid_scores(self):
        from evals.phase7.phase7_manual_score import load_manual_scores

        scores = [{"case_id": "p7-01", "reviewer": "alice", "scores": {"clarity": 8.0}}]
        path = _write_scores_file(scores)
        try:
            result = load_manual_scores(path)
            assert len(result.records) == 1
            assert result.records[0].case_id == "p7-01"
        finally:
            Path(path).unlink()

    def test_rejects_unknown_case_id(self):
        from evals.phase7.phase7_manual_score import load_manual_scores

        scores = [{"case_id": "unknown-999", "reviewer": "alice", "scores": {"clarity": 8.0}}]
        path = _write_scores_file(scores)
        try:
            with pytest.raises(ValueError, match="unknown case_id"):
                load_manual_scores(path, valid_case_ids=frozenset({"p7-01"}))
        finally:
            Path(path).unlink()

    def test_rejects_invalid_score_value(self):
        from evals.phase7.phase7_manual_score import load_manual_scores

        scores = [{"case_id": "p7-01", "reviewer": "alice", "scores": {"clarity": 999.0}}]
        path = _write_scores_file(scores)
        try:
            with pytest.raises(ValueError, match="0..10"):
                load_manual_scores(path)
        finally:
            Path(path).unlink()

    def test_duplicate_case_id_overwrite(self):
        from evals.phase7.phase7_manual_score import load_manual_scores

        scores = [
            {"case_id": "c1", "reviewer": "alice", "scores": {"a": 5.0}},
            {"case_id": "c1", "reviewer": "bob", "scores": {"a": 8.0}},
        ]
        path = _write_scores_file(scores)
        try:
            result = load_manual_scores(path)
            assert len(result.records) == 1
            assert result.records[0].reviewer == "bob"
            assert result.records[0].scores["a"] == 8.0
        finally:
            Path(path).unlink()

    def test_rejects_empty_scores(self):
        from evals.phase7.phase7_manual_score import load_manual_scores

        path = _write_scores_file([])
        try:
            with pytest.raises(ValueError, match="at least 1 record"):
                load_manual_scores(path)
        finally:
            Path(path).unlink()

    def test_merge_into_report(self):
        from evals.phase7.phase7_manual_score import (
            load_manual_scores,
            merge_manual_scores_into_report,
        )

        scores = [
            {"case_id": "c1", "reviewer": "alice", "scores": {"clarity": 8.0, "accuracy": 7.0}}
        ]
        path = _write_scores_file(scores)
        try:
            ms = load_manual_scores(path)
            report = {"per_case_results": [{"case_id": "c1", "metrics": {}}]}
            merged = merge_manual_scores_into_report(report, ms)
            assert merged["per_case_results"][0]["manual_score"]["reviewer"] == "alice"
            assert merged["manual_score_summary"]["dimensions"]["clarity"]["avg"] == 8.0
        finally:
            Path(path).unlink()
