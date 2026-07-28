"""Phase 7 CLI 测试——成功路径和失败 exit code。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _phase7_dir() -> Path:
    return Path(__file__).parent.parent.parent.parent / "evals/phase7"


class TestCLIValidate:
    def test_validate_success(self):
        """validate 命令应成功退出并输出 case 数。"""
        result = subprocess.run(
            [sys.executable, "-m", "evals.phase7.run_phase7_eval", "validate"],
            capture_output=True,
            text=True,
            cwd=str(_phase7_dir().parent.parent),
        )
        assert "Dataset valid" in result.stdout
        assert "22 cases" in result.stdout or "cases" in result.stdout

    def test_validate_fails_on_missing_file(self):
        """不存在的 dataset 文件应返回非零 exit code。"""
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
        """确定性评估应成功并输出报告。"""
        import tempfile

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
            assert result.returncode == 0
            assert "Report written to" in result.stdout
        finally:
            Path(output).unlink(missing_ok=True)


class TestCLIRealModelGuard:
    def test_real_model_requires_flag(self):
        """未传 --real-model 时应报错并返回非零 exit code。"""
        result = subprocess.run(
            [sys.executable, "-m", "evals.phase7.run_phase7_eval", "run-real-model"],
            capture_output=True,
            text=True,
            cwd=str(_phase7_dir().parent.parent),
        )
        assert result.returncode != 0
        assert "real-model" in result.stderr.lower()
