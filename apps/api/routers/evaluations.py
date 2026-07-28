"""Evaluation API router——Phase 7 Baseline 只读接口。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/evaluations", tags=["evaluations"])

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
_BASELINE_PATH = _REPOSITORY_ROOT / "evals" / "phase7" / "phase7_baseline_report.json"


def _load_baseline() -> dict[str, Any]:
    """读取并验证 Phase 7 baseline report。"""
    if not _BASELINE_PATH.is_file():
        raise HTTPException(
            status_code=503,
            detail="Phase 7 baseline report 文件不存在",
        )
    try:
        data = json.loads(_BASELINE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        raise HTTPException(
            status_code=500,
            detail="Phase 7 baseline report 文件格式错误",
        ) from e
    if not isinstance(data, dict):
        raise HTTPException(
            status_code=500,
            detail="Phase 7 baseline report 顶层结构错误",
        )
    required_keys = {
        "dataset_version",
        "generated_at",
        "total_cases",
        "executed_cases",
        "failed_cases",
        "aggregate_metrics",
        "configurations",
        "per_case_results",
        "real_model_used",
        "token_usage_available",
    }
    missing = required_keys - data.keys()
    if missing:
        raise HTTPException(
            status_code=500,
            detail=f"Phase 7 baseline report 缺少必需字段: {', '.join(sorted(missing))}",
        )
    return data


@router.get("/phase7/baseline")
def get_phase7_baseline() -> dict[str, Any]:
    """返回 Phase 7 deterministic baseline report（只读）。

    不运行 Evaluation、不调用模型、不写数据库。
    """
    data = _load_baseline()
    return {
        "report_version": data.get("report_version", "unknown"),
        "dataset_version": data["dataset_version"],
        "generated_at": data["generated_at"],
        "total_cases": data["total_cases"],
        "executed_cases": data["executed_cases"],
        "failed_cases": data["failed_cases"],
        "real_model_used": data["real_model_used"],
        "token_usage_available": data["token_usage_available"],
        "token_usage_note": data.get("token_usage_note"),
        "recommendation": data.get("recommendation"),
        "aggregate_metrics": data["aggregate_metrics"],
        "configurations": data["configurations"],
        "per_case_results": data["per_case_results"],
        "errors": data.get("errors", []),
    }
