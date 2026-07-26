"""Evaluation dataset loader 与 container。

加载 JSONL corpus 和 cases，Pydantic 严格校验，交叉验证。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ConfigDict

# ------------------------------------------------------------------ #
# Pydantic record models
# ------------------------------------------------------------------ #


class RetrievalCorpusRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    document_id: UUID
    document_version_id: UUID
    chunk_id: UUID
    chunk_index: int
    text: str
    source_type: str
    filename: str | None = None
    page_number: int | None = None
    slide_number: int | None = None
    sheet_name: str | None = None
    cell_range: str | None = None
    heading_path: tuple[str, ...] = ()


class RetrievalEvaluationCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    project_id: UUID
    query: str
    relevant_chunk_ids: tuple[UUID, ...]
    tags: tuple[str, ...] = ()
    notes: str | None = None


class RetrievalPredictionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    predicted_chunk_ids: tuple[UUID, ...]


# ------------------------------------------------------------------ #
# Dataset container
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class RetrievalEvaluationDataset:
    corpus: tuple[RetrievalCorpusRecord, ...]
    cases: tuple[RetrievalEvaluationCase, ...]
    chunk_by_id: dict[UUID, RetrievalCorpusRecord]


# ------------------------------------------------------------------ #
# Loader
# ------------------------------------------------------------------ #


def _read_jsonl(path: Path, label: str) -> list[dict[str, object]]:
    if not path.exists():
        raise FileNotFoundError(f"{label} 文件不存在: {path}")
    records: list[dict[str, object]] = []
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as e:
                raise ValueError(f"{label} 第 {lineno} 行 JSON 解析失败: {e}") from e
            if not isinstance(obj, dict):
                raise ValueError(f"{label} 第 {lineno} 行不是 JSON 对象")
            records.append(obj)
    return records


def load_dataset(corpus_path: str | Path, cases_path: str | Path) -> RetrievalEvaluationDataset:
    corpus_raw = _read_jsonl(Path(corpus_path), "corpus")
    cases_raw = _read_jsonl(Path(cases_path), "cases")

    corpus = tuple(RetrievalCorpusRecord.model_validate(r) for r in corpus_raw)
    cases = tuple(RetrievalEvaluationCase.model_validate(r) for r in cases_raw)

    # 校验
    if not corpus:
        raise ValueError("corpus 不能为空")
    if not cases:
        raise ValueError("cases 不能为空")

    chunk_by_id: dict[UUID, RetrievalCorpusRecord] = {}
    for c in corpus:
        if c.chunk_id in chunk_by_id:
            raise ValueError(f"corpus chunk_id 重复: {c.chunk_id}")
        chunk_by_id[c.chunk_id] = c

    # 至少两个 project
    project_ids = {r.project_id for r in corpus}
    if len(project_ids) < 2:
        raise ValueError("corpus 必须包含至少 2 个 project")

    case_ids: set[str] = set()
    for case in cases:
        if case.case_id in case_ids:
            raise ValueError(f"case_id 重复: {case.case_id}")
        case_ids.add(case.case_id)
        if not case.relevant_chunk_ids:
            raise ValueError(f"case {case.case_id}: relevant_chunk_ids 不能为空")
        if len(set(case.relevant_chunk_ids)) != len(case.relevant_chunk_ids):
            raise ValueError(f"case {case.case_id}: relevant_chunk_ids 存在重复")
        for cid in case.relevant_chunk_ids:
            if cid not in chunk_by_id:
                raise ValueError(f"case {case.case_id}: relevant_chunk_id {cid} 不存在于 corpus")
            if chunk_by_id[cid].project_id != case.project_id:
                raise ValueError(
                    f"case {case.case_id}: relevant_chunk_id {cid} "
                    f"project_id={chunk_by_id[cid].project_id}，"
                    f"与 case.project_id={case.project_id} 不一致"
                )

    return RetrievalEvaluationDataset(corpus=corpus, cases=cases, chunk_by_id=chunk_by_id)
