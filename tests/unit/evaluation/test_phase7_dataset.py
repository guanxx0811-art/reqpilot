"""Phase 7 Dataset loader 测试。"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest


def _tmp_jsonl(*lines: str) -> str:
    """创建临时 JSONL 文件并写入，返回路径。"""
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
    ) as f:
        for line in lines:
            f.write(line + "\n")
        return f.name


_BASE_CASE = {
    "case_id": "test-{}",
    "title": "T",
    "description": "D",
    "task": "test task",
    "category": "test",
    "evidence": [{"evidence_id": "E1", "text": "test evidence text", "reference": "doc §1"}],
    "expected_requirement_types": [],
    "expected_issue_categories": [],
    "expected_human_review": False,
    "expected_citation_ids": [],
    "tags": [],
}


def _make_case(i: int, **overrides) -> dict:
    d = {k: v for k, v in _BASE_CASE.items()}
    d["case_id"] = d["case_id"].format(i)
    d.update(overrides)
    return d


class TestPhase7DatasetLoader:
    def test_load_valid_dataset(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        path = _dataset_path()
        dataset = load_phase7_eval_dataset(str(path))
        assert len(dataset.cases) >= 20
        c0 = dataset.cases[0]
        assert c0.case_id == "p7-01-normal-functional"
        assert c0.task != ""
        assert len(c0.evidence) >= 1
        assert c0.evidence[0].evidence_id != ""

    def test_each_case_has_task_and_evidence(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        path = _dataset_path()
        dataset = load_phase7_eval_dataset(str(path))
        for case in dataset.cases:
            assert case.task.strip(), f"{case.case_id}: task is empty"
            assert len(case.evidence) >= 1, f"{case.case_id}: no evidence"
            eids = {e.evidence_id for e in case.evidence}
            assert len(eids) == len(case.evidence), f"{case.case_id}: duplicate evidence_id"

    def test_rejects_unknown_expected_citation(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        lines = [json.dumps(_make_case(i)) for i in range(20)]
        lines.append(json.dumps(_make_case(20, case_id="bad-cite", expected_citation_ids=["E99"])))
        tmp = _tmp_jsonl(*lines)
        try:
            with pytest.raises(ValueError, match="expected_citation_ids"):
                load_phase7_eval_dataset(tmp)
        finally:
            Path(tmp).unlink()

    def test_rejects_duplicate_case_id(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        lines = [json.dumps(_make_case(0)) for _ in range(2)]
        lines += [json.dumps(_make_case(i)) for i in range(1, 21)]
        tmp = _tmp_jsonl(*lines)
        try:
            with pytest.raises(ValueError, match="duplicate case_id"):
                load_phase7_eval_dataset(tmp)
        finally:
            Path(tmp).unlink()

    def test_rejects_insufficient_cases(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        lines = [json.dumps(_make_case(i)) for i in range(5)]
        tmp = _tmp_jsonl(*lines)
        try:
            with pytest.raises(ValueError, match="at least 20 cases"):
                load_phase7_eval_dataset(tmp)
        finally:
            Path(tmp).unlink()

    def test_rejects_duplicate_evidence_id(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        lines = [json.dumps(_make_case(i)) for i in range(20)]
        lines.append(
            json.dumps(
                _make_case(
                    20,
                    case_id="dup-ev",
                    evidence=[
                        {"evidence_id": "E1", "text": "a", "reference": "r1"},
                        {"evidence_id": "E1", "text": "b", "reference": "r2"},
                    ],
                )
            )
        )
        tmp = _tmp_jsonl(*lines)
        try:
            with pytest.raises(ValueError, match="duplicate evidence_id"):
                load_phase7_eval_dataset(tmp)
        finally:
            Path(tmp).unlink()

    def test_malformed_json_rejected(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        lines = [json.dumps(_make_case(i)) for i in range(20)]
        lines.append("not json {{{{{")
        tmp = _tmp_jsonl(*lines)
        try:
            with pytest.raises(ValueError, match="JSON parse error"):
                load_phase7_eval_dataset(tmp)
        finally:
            Path(tmp).unlink()


def _dataset_path() -> Path:
    return Path(__file__).parent.parent.parent.parent / "evals/phase7/phase7_eval_cases.jsonl"
