"""Phase 7 Dataset loader 测试。"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest


class TestPhase7DatasetLoader:
    """Dataset loader 核心行为测试。"""

    def test_load_valid_dataset(self):
        """加载合法 22-case dataset。"""
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        path = Path(__file__).parent.parent.parent.parent / "evals/phase7/phase7_eval_cases.jsonl"
        dataset = load_phase7_eval_dataset(str(path))
        assert len(dataset.cases) >= 20
        assert dataset.cases[0].case_id == "p7-01-normal-functional"

    def test_rejects_malformed_case(self):
        """malformed JSON 行明确报错。"""
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
        ) as f:
            # 至少需要 20 行合法数据 + 1 行非法数据才不会触发 MIN_CASES 检查
            for i in range(20):
                f.write(
                    json.dumps(
                        {
                            "case_id": f"ok-{i}",
                            "title": "t",
                            "description": "d",
                            "expected_requirement_count_min": 0,
                            "expected_requirement_count_max": 5,
                            "expected_requirement_types": [],
                            "must_have_titles": [],
                            "min_citation_ids_per_req": 0,
                            "expected_issue_categories": [],
                            "expected_min_issues": 0,
                            "expected_human_review": False,
                            "expected_risk_levels": [],
                            "must_not_contain": [],
                            "category": "test",
                            "tags": [],
                        }
                    )
                    + "\n"
                )
            f.write("not valid json {{{{{\n")
            tmp = f.name

        try:
            with pytest.raises(ValueError, match="JSON parse error"):
                load_phase7_eval_dataset(tmp)
        finally:
            Path(tmp).unlink()

    def test_rejects_duplicate_case_id(self):
        """重复 case_id 明确报错。"""
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
        ) as f:
            for _ in range(2):
                f.write(
                    json.dumps(
                        {
                            "case_id": "dup-1",
                            "title": "t",
                            "description": "d",
                            "expected_requirement_count_min": 0,
                            "expected_requirement_count_max": 5,
                            "expected_requirement_types": [],
                            "must_have_titles": [],
                            "min_citation_ids_per_req": 0,
                            "expected_issue_categories": [],
                            "expected_min_issues": 0,
                            "expected_human_review": False,
                            "expected_risk_levels": [],
                            "must_not_contain": [],
                            "category": "test",
                            "tags": [],
                        }
                    )
                    + "\n"
                )
            for i in range(19):
                f.write(
                    json.dumps(
                        {
                            "case_id": f"ok-{i}",
                            "title": "t",
                            "description": "d",
                            "expected_requirement_count_min": 0,
                            "expected_requirement_count_max": 5,
                            "expected_requirement_types": [],
                            "must_have_titles": [],
                            "min_citation_ids_per_req": 0,
                            "expected_issue_categories": [],
                            "expected_min_issues": 0,
                            "expected_human_review": False,
                            "expected_risk_levels": [],
                            "must_not_contain": [],
                            "category": "test",
                            "tags": [],
                        }
                    )
                    + "\n"
                )
            tmp = f.name

        try:
            with pytest.raises(ValueError, match="duplicate case_id"):
                load_phase7_eval_dataset(tmp)
        finally:
            Path(tmp).unlink()

    def test_rejects_insufficient_cases(self):
        """少于 20 cases 明确报错。"""
        from evals.phase7.phase7_eval_dataset import load_phase7_eval_dataset

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
        ) as f:
            for i in range(5):
                f.write(
                    json.dumps(
                        {
                            "case_id": f"ok-{i}",
                            "title": "t",
                            "description": "d",
                            "expected_requirement_count_min": 0,
                            "expected_requirement_count_max": 5,
                            "expected_requirement_types": [],
                            "must_have_titles": [],
                            "min_citation_ids_per_req": 0,
                            "expected_issue_categories": [],
                            "expected_min_issues": 0,
                            "expected_human_review": False,
                            "expected_risk_levels": [],
                            "must_not_contain": [],
                            "category": "test",
                            "tags": [],
                        }
                    )
                    + "\n"
                )
            tmp = f.name

        try:
            with pytest.raises(ValueError, match="at least 20 cases"):
                load_phase7_eval_dataset(tmp)
        finally:
            Path(tmp).unlink()

    def test_field_validators_reject_bool_for_int(self):
        """bool 值用于 int 字段应被 Pydantic 拒绝。"""
        from evals.phase7.phase7_eval_dataset import Phase7EvalCase

        data = {
            "case_id": "test-1",
            "title": "t",
            "description": "d",
            "expected_requirement_count_min": True,  # bool 不应接受
            "expected_requirement_count_max": 5,
            "expected_requirement_types": [],
            "must_have_titles": [],
            "min_citation_ids_per_req": 0,
            "expected_issue_categories": [],
            "expected_min_issues": 0,
            "expected_human_review": False,
            "expected_risk_levels": [],
            "must_not_contain": [],
            "category": "test",
            "tags": [],
        }
        with pytest.raises(ValueError):
            Phase7EvalCase.model_validate(data)
