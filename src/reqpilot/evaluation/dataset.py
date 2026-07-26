"""Evaluation dataset loader 与 container。

加载 JSONL corpus 和 cases，Pydantic 严格校验，交叉验证。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

from reqpilot.application.ingestion.models import make_chunk_id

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

    @field_validator("chunk_index", mode="before")
    @classmethod
    def _validate_chunk_index(cls, v: object) -> int:
        if isinstance(v, bool):
            raise ValueError("chunk_index 不允许 bool")
        if not isinstance(v, int):
            raise ValueError("chunk_index 必须为 int")
        if v < 0:
            raise ValueError("chunk_index 必须 >= 0")
        return v

    @field_validator("text")
    @classmethod
    def _validate_text(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("text 必须为 str")
        if not v.strip():
            raise ValueError("text strip 后不能为空")
        return v

    @field_validator("source_type")
    @classmethod
    def _validate_source_type(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("source_type 必须为 str")
        if not v.strip():
            raise ValueError("source_type strip 后不能为空")
        return v

    @field_validator("filename")
    @classmethod
    def _validate_filename(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("filename 如存在必须非空白")
        return v

    @field_validator("page_number", mode="before")
    @classmethod
    def _validate_page_number(cls, v: object) -> int | None:
        if v is None:
            return None
        if isinstance(v, bool):
            raise ValueError("page_number 不允许 bool")
        if not isinstance(v, int):
            raise ValueError("page_number 必须为 int")
        if v <= 0:
            raise ValueError("page_number 必须 > 0")
        return v

    @field_validator("slide_number", mode="before")
    @classmethod
    def _validate_slide_number(cls, v: object) -> int | None:
        if v is None:
            return None
        if isinstance(v, bool):
            raise ValueError("slide_number 不允许 bool")
        if not isinstance(v, int):
            raise ValueError("slide_number 必须为 int")
        if v <= 0:
            raise ValueError("slide_number 必须 > 0")
        return v

    @field_validator("sheet_name")
    @classmethod
    def _validate_sheet_name(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("sheet_name 如存在必须非空白")
        return v

    @field_validator("cell_range")
    @classmethod
    def _validate_cell_range(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("cell_range 如存在必须非空白")
        return v

    @field_validator("heading_path")
    @classmethod
    def _validate_heading_path(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        for item in v:
            if not isinstance(item, str) or not item.strip():
                raise ValueError("heading_path 每项必须为非空白字符串")
        return v


class RetrievalEvaluationCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    project_id: UUID
    query: str
    relevant_chunk_ids: tuple[UUID, ...]
    tags: tuple[str, ...] = ()
    notes: str | None = None

    @field_validator("case_id")
    @classmethod
    def _validate_case_id(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("case_id 必须为 str")
        if not v.strip():
            raise ValueError("case_id strip 后不能为空")
        return v

    @field_validator("query")
    @classmethod
    def _validate_query(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("query 必须为 str")
        if not v.strip():
            raise ValueError("query strip 后不能为空")
        if len(v) > 4096:
            raise ValueError("query 最大 4096 chars")
        return v

    @field_validator("relevant_chunk_ids")
    @classmethod
    def _validate_relevant_chunk_ids(cls, v: tuple[UUID, ...]) -> tuple[UUID, ...]:
        if not v:
            raise ValueError("relevant_chunk_ids 至少需要一个 chunk_id")
        if len(set(v)) != len(v):
            raise ValueError("relevant_chunk_ids 不允许重复")
        return v

    @field_validator("tags")
    @classmethod
    def _validate_tags(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        for tag in v:
            if not isinstance(tag, str) or not tag.strip():
                raise ValueError("tags 每项必须非空白")
        if len(set(v)) != len(v):
            raise ValueError("tags 不允许重复")
        return v

    @field_validator("notes")
    @classmethod
    def _validate_notes(cls, v: str | None) -> str | None:
        if v is not None:
            return v.strip()
        return v


class RetrievalPredictionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    predicted_chunk_ids: tuple[UUID, ...]

    @field_validator("case_id")
    @classmethod
    def _validate_case_id(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("case_id 必须为 str")
        if not v.strip():
            raise ValueError("case_id strip 后不能为空")
        return v

    @field_validator("predicted_chunk_ids")
    @classmethod
    def _validate_predicted_chunk_ids(cls, v: tuple[UUID, ...]) -> tuple[UUID, ...]:
        if len(set(v)) != len(v):
            raise ValueError("predicted_chunk_ids 不允许重复")
        return v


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
    seen_vid_idx: set[tuple[UUID, int]] = set()
    for c in corpus:
        if c.chunk_id in chunk_by_id:
            raise ValueError(f"corpus chunk_id 重复: {c.chunk_id}")
        # chunk_id 必须满足 make_chunk_id 不变量
        expected_id = make_chunk_id(c.document_version_id, c.chunk_index)
        if c.chunk_id != expected_id:
            raise ValueError(
                f"corpus chunk_id={c.chunk_id} 与 "
                f"make_chunk_id(document_version_id={c.document_version_id}, "
                f"chunk_index={c.chunk_index})={expected_id} 不一致"
            )
        # 同 version + 同 chunk_index 导致 duplicate ID（理论上 make_chunk_id 是唯一的，
        # 但任一改变都意味着数据错误）
        key = (c.document_version_id, c.chunk_index)
        if key in seen_vid_idx:
            raise ValueError(
                f"corpus document_version_id={c.document_version_id} "
                f"chunk_index={c.chunk_index} 重复，会产生 duplicate chunk_id"
            )
        seen_vid_idx.add(key)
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
