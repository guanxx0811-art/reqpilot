"""Phase 7 CLI 测试。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


def _phase7_dir() -> Path:
    return Path(__file__).parent.parent.parent.parent / "evals/phase7"


class TestCLIValidate:
    def test_validate_success(self):
        result = subprocess.run(
            [sys.executable, "-m", "evals.phase7.run_phase7_eval", "validate"],
            capture_output=True,
            text=True,
            cwd=str(_phase7_dir().parent.parent),
        )
        assert "Dataset valid" in result.stdout
        assert "cases" in result.stdout

    def test_validate_fails_missing(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "evals.phase7.run_phase7_eval",
                "validate",
                "--dataset",
                "/nonexistent/file.jsonl",
            ],
            capture_output=True,
            text=True,
            cwd=str(_phase7_dir().parent.parent),
        )
        assert result.returncode != 0


class TestCLIDeterministic:
    def test_run_deterministic_success(self):
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            output = f.name
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "evals.phase7.run_phase7_eval",
                    "run-deterministic",
                    "--output",
                    output,
                ],
                capture_output=True,
                text=True,
                cwd=str(_phase7_dir().parent.parent),
            )
            assert result.returncode == 0, f"stderr: {result.stderr}"
            assert "Report written to" in result.stdout
        finally:
            Path(output).unlink(missing_ok=True)

    def test_unknown_predictions_rejected(self):
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False, mode="w") as f:
            f.write(
                json.dumps(
                    {
                        "case_id": "unknown-999",
                        "output_valid": True,
                        "predicted_requirement_types": [],
                        "predicted_issue_categories": [],
                        "citation_ids": [],
                        "required_fields_total": 0,
                        "required_fields_valid": 0,
                        "actual_human_review": False,
                    }
                )
                + "\n"
            )
            pred_path = f.name
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            output = f.name
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "evals.phase7.run_phase7_eval",
                    "run-deterministic",
                    "--predictions",
                    pred_path,
                    "--output",
                    output,
                ],
                capture_output=True,
                text=True,
                cwd=str(_phase7_dir().parent.parent),
            )
            assert result.returncode != 0
            assert "unknown" in result.stderr.lower()
        finally:
            Path(pred_path).unlink(missing_ok=True)
            Path(output).unlink(missing_ok=True)


class TestCLIRealModelGuard:
    def test_real_model_requires_flag(self):
        result = subprocess.run(
            [sys.executable, "-m", "evals.phase7.run_phase7_eval", "run-real-model"],
            capture_output=True,
            text=True,
            cwd=str(_phase7_dir().parent.parent),
        )
        assert result.returncode != 0


class TestCLIAggregate:
    def test_aggregate_two_reports(self):
        # 生成两份 deterministic report
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f1:
            r1 = f1.name
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f2:
            r2 = f2.name
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f3:
            r_out = f3.name

        try:
            # 生成第一份 report
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "evals.phase7.run_phase7_eval",
                    "run-deterministic",
                    "--output",
                    r1,
                ],
                capture_output=True,
                cwd=str(_phase7_dir().parent.parent),
            )
            # 生成第二份 report
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "evals.phase7.run_phase7_eval",
                    "run-deterministic",
                    "--output",
                    r2,
                ],
                capture_output=True,
                cwd=str(_phase7_dir().parent.parent),
            )

            # aggregate
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "evals.phase7.run_phase7_eval",
                    "aggregate",
                    "--reports",
                    r1,
                    r2,
                    "--output",
                    r_out,
                ],
                capture_output=True,
                text=True,
                cwd=str(_phase7_dir().parent.parent),
            )
            assert result.returncode == 0

            with open(r_out, encoding="utf-8") as f:
                agg = json.load(f)
            assert agg["aggregate_version"] == "1.0.0"
            assert len(agg["source_reports"]) == 2
            # 验证 aggregate_metrics 被计算
            am = agg.get("aggregate_metrics", {})
            assert "schema_valid_rate" in am
            assert "all_correct_rate" in am
        finally:
            Path(r1).unlink(missing_ok=True)
            Path(r2).unlink(missing_ok=True)
            Path(r_out).unlink(missing_ok=True)

    def test_aggregate_malformed_reports(self):
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            f.write(b"not json")
            bad = f.name
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            out = f.name
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "evals.phase7.run_phase7_eval",
                    "aggregate",
                    "--reports",
                    bad,
                    "--output",
                    out,
                ],
                capture_output=True,
                text=True,
                cwd=str(_phase7_dir().parent.parent),
            )
            assert result.returncode != 0
        finally:
            Path(bad).unlink(missing_ok=True)
            Path(out).unlink(missing_ok=True)
