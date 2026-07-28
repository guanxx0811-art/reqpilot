"""Phase 7 Manual Score 导入——支持从版本化 JSON 导入人工评分。

格式：
[{"case_id": "p7-01", "reviewer": "alice", "scores": {"clarity": 4, "accuracy": 3}, ...}, ...]

要求：
- case_id 必须能与 Dataset 对应
- 重复 case_id 取最后一个（overwrite）
- 未知 case_id 明确报错
- 非法分值明确报错
- 不写入生产数据库
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, field_validator


class ManualScoreRecord(BaseModel):
    """单条人工评分记录。"""

    model_config = ConfigDict(extra="forbid")

    case_id: str
    reviewer: str
    scores: dict[str, float]
    comment: str | None = None
    reviewed_at: str | None = None

    @field_validator("case_id")
    @classmethod
    def _validate_case_id(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("case_id 不能为空")
        return v.strip()

    @field_validator("reviewer")
    @classmethod
    def _validate_reviewer(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("reviewer 不能为空")
        return v.strip()

    @field_validator("scores")
    @classmethod
    def _validate_scores(cls, v: dict[str, float]) -> dict[str, float]:
        if not isinstance(v, dict):
            raise ValueError("scores 必须为 dict")
        if not v:
            raise ValueError("scores 不能为空")
        for key, val in v.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError(f"score key 必须为 non-blank str: {key!r}")
            if isinstance(val, bool):
                raise ValueError(f"score 不允许 bool: {key}")
            if not isinstance(val, (int, float)):
                raise ValueError(f"score 必须为数值: {key}")
            fval = float(val)
            if not (0.0 <= fval <= 10.0):
                raise ValueError(f"score 必须在 0..10: {key}={fval}")
        return {k.strip(): float(v) for k, v in v.items()}

    @field_validator("comment")
    @classmethod
    def _validate_comment(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            return None
        return v

    @field_validator("reviewed_at")
    @classmethod
    def _validate_reviewed_at(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            return None
        return v


@dataclass(frozen=True, slots=True)
class ManualScoreSet:
    records: tuple[ManualScoreRecord, ...]
    by_case_id: dict[str, ManualScoreRecord]


def load_manual_scores(
    path: str | Path, *, valid_case_ids: frozenset[str] | None = None
) -> ManualScoreSet:
    """从 JSON 文件加载人工评分。

    Args:
        path: JSON 文件路径（array of ManualScoreRecord）
        valid_case_ids: 若提供，则未知 case_id 报错

    Raises:
        FileNotFoundError: 文件不存在
        ValueError: JSON 格式错误、record 校验失败、unknown case_id、empty
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Manual scores file not found: {path}")

    with open(path, encoding="utf-8") as f:
        try:
            raw = json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError(f"Manual scores JSON parse error: {e}") from e

    if not isinstance(raw, list):
        raise ValueError("Manual scores must be a JSON array")

    records: list[ManualScoreRecord] = []
    seen: set[str] = set()
    for i, obj in enumerate(raw):
        if not isinstance(obj, dict):
            raise ValueError(f"item[{i}] not a JSON object")
        record = ManualScoreRecord.model_validate(obj)
        if valid_case_ids is not None and record.case_id not in valid_case_ids:
            raise ValueError(f"unknown case_id: {record.case_id}")
        if record.case_id in seen:
            # 重复 case_id：取最后一个（overwrite），之前的从 records 中移除
            records = [r for r in records if r.case_id != record.case_id]
        seen.add(record.case_id)
        records.append(record)

    if not records:
        raise ValueError("Manual scores must contain at least 1 record")

    return ManualScoreSet(
        records=tuple(records),
        by_case_id={r.case_id: r for r in records},
    )


def merge_manual_scores_into_report(
    report: dict,
    manual_scores: ManualScoreSet,
) -> dict:
    """将人工评分合并到评估报告。

    为每个有评分的 case 追加 manual_score 字段，并添加 manual_score_summary。
    不修改原 report。
    """
    import copy

    merged = copy.deepcopy(report)
    per_case = merged.get("per_case_results", [])
    scored_count = 0

    for case_result in per_case:
        cid = case_result.get("case_id")
        if cid and cid in manual_scores.by_case_id:
            score_rec = manual_scores.by_case_id[cid]
            case_result["manual_score"] = {
                "reviewer": score_rec.reviewer,
                "scores": score_rec.scores,
                "comment": score_rec.comment,
                "reviewed_at": score_rec.reviewed_at,
            }
            scored_count += 1

    # 计算人工评分摘要
    all_scores: dict[str, list[float]] = {}
    for rec in manual_scores.records:
        for dim, val in rec.scores.items():
            all_scores.setdefault(dim, []).append(val)

    summary: dict[str, dict[str, float]] = {}
    for dim, vals in all_scores.items():
        summary[dim] = {
            "count": len(vals),
            "avg": round(sum(vals) / len(vals), 2),
            "min": round(min(vals), 2),
            "max": round(max(vals), 2),
        }

    merged["manual_score_summary"] = {
        "total_scored_cases": scored_count,
        "dimensions": summary,
    }

    return merged
