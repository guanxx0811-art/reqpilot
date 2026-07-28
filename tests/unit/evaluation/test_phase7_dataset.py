"""Phase 7 Dataset loader 测试。"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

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

        path = Path(__file__).parent.parent.parent.parent / "evals/phase7/phase7_eval_cases.jsonl"
        dataset = load_phase7_eval_dataset(str(path))
        assert len(dataset.cases) >= 20
        c0 = dataset.cases[0]
        assert c0.case_id == "p7-01-normal-functional"
        assert c0.task != ""
        assert len(c0.evidence) >= 1
        assert c0.evidence[0].evidence_id != ""

    def test_each_case_has_task_and_evidence(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        path = Path(__file__).parent.parent.parent.parent / "evals/phase7/phase7_eval_cases.jsonl"
        dataset = load_phase7_eval_dataset(str(path))
        for case in dataset.cases:
            assert case.task.strip(), f"{case.case_id}: task is empty"
            assert len(case.evidence) >= 1, f"{case.case_id}: no evidence"
            eids = {e.evidence_id for e in case.evidence}
            assert len(eids) == len(case.evidence), f"{case.case_id}: duplicate evidence_id"

    def test_rejects_unknown_expected_citation(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False, encoding="utf-8") as f:
            for i in range(20):
                f.write(json.dumps(_make_case(i)) + "\n")
            # 最后一个 case 的 expected_citation 引用不存在的 evidence
            f.write(json.dumps(_make_case(
                20, case_id="bad-cite",
                expected_citation_ids=["E99"],
            )) + "\n")
            tmp = f.name
        try:
            with pytest.raises(ValueError, match="expected_citation_ids"):
                load_phase7_eval_dataset(tmp)
        finally:
            Path(tmp).unlink()

    def test_rejects_duplicate_case_id(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False, encoding="utf-8") as f:
            for _ in range(2):
                f.write(json.dumps(_make_case(0)) + "\n")
            for i in range(1, 21):
                f.write(json.dumps(_make_case(i)) + "\n")
            tmp = f.name
        try:
            with pytest.raises(ValueError, match="duplicate case_id"):
                load_phase7_eval_dataset(tmp)
        finally:
            Path(tmp).unlink()

    def test_rejects_insufficient_cases(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False, encoding="utf-8") as f:
            for i in range(5):
                f.write(json.dumps(_make_case(i)) + "\n")
            tmp = f.name
        try:
            with pytest.raises(ValueError, match="at least 20 cases"):
                load_phase7_eval_dataset(tmp)
        finally:
            Path(tmp).unlink()

    def test_rejects_duplicate_evidence_id(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
        ) as f:
            for i in range(20):
                f.write(json.dumps(_make_case(i)) + "\n")
            # 同一个 Case 内两个 E1
            f.write(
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
                + "\n"
            )
            tmp = f.name
        try:
            with pytest.raises(ValueError, match="duplicate evidence_id"):
                load_phase7_eval_dataset(tmp)
        finally:
            Path(tmp).unlink()

    def test_malformed_json_rejected(self):
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False, encoding="utf-8") as f:
            for i in range(20):
                f.write(json.dumps(_make_case(i)) + "\n")
            f.write("not json {{{{{\n")
            tmp = f.name
        try:
            with pytest.raises(ValueError, match="JSON parse error"):
                load_phase7_eval_dataset(tmp)
        finally:
            Path(tmp).unlink()
