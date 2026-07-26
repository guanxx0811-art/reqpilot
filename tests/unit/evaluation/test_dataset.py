"""Evaluation dataset loader 单元测试。"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from uuid import UUID

import pytest

from reqpilot.evaluation.dataset import (
    RetrievalCorpusRecord,
    RetrievalEvaluationCase,
    RetrievalPredictionRecord,
    load_dataset,
)


def _write_jsonl(path: Path, records: list[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")


class TestCorpusRecord:
    def test_valid(self) -> None:
        r = RetrievalCorpusRecord(
            project_id=UUID("00000000-0000-0000-0000-000000000001"),
            document_id=UUID("10000000-0000-0000-0000-000000000001"),
            document_version_id=UUID("11000000-0000-0000-0000-000000000001"),
            chunk_id=UUID("a0000000-0000-0000-0000-000000000001"),
            chunk_index=0,
            text="hello",
            source_type="paragraph",
        )
        assert r.text == "hello"


class TestCaseRecord:
    def test_valid(self) -> None:
        r = RetrievalEvaluationCase(
            case_id="case_001",
            project_id=UUID("00000000-0000-0000-0000-000000000001"),
            query="test",
            relevant_chunk_ids=(UUID("a0000000-0000-0000-0000-000000000001"),),
        )
        assert r.case_id == "case_001"


class TestPredictionRecord:
    def test_valid(self) -> None:
        r = RetrievalPredictionRecord(
            case_id="case_001",
            predicted_chunk_ids=(UUID("a0000000-0000-0000-0000-000000000001"),),
        )
        assert r.case_id == "case_001"

    def test_empty_prediction_ok(self) -> None:
        r = RetrievalPredictionRecord(case_id="case_001", predicted_chunk_ids=())
        assert r.predicted_chunk_ids == ()


class TestLoadDataset:
    def test_valid(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cp = Path(td) / "corpus.jsonl"
            cs = Path(td) / "cases.jsonl"
            _write_jsonl(
                cp,
                [
                    {
                        "project_id": "00000000-0000-0000-0000-000000000001",
                        "document_id": "10000000-0000-0000-0000-000000000001",
                        "document_version_id": "11000000-0000-0000-0000-000000000001",
                        "chunk_id": "a0000000-0000-0000-0000-000000000001",
                        "chunk_index": 0,
                        "text": "c1",
                        "source_type": "paragraph",
                    },
                    {
                        "project_id": "00000000-0000-0000-0000-000000000002",
                        "document_id": "20000000-0000-0000-0000-000000000001",
                        "document_version_id": "21000000-0000-0000-0000-000000000001",
                        "chunk_id": "b0000000-0000-0000-0000-000000000001",
                        "chunk_index": 0,
                        "text": "c2",
                        "source_type": "paragraph",
                    },
                ],
            )
            _write_jsonl(
                cs,
                [
                    {
                        "case_id": "case_001",
                        "project_id": "00000000-0000-0000-0000-000000000001",
                        "query": "q1",
                        "relevant_chunk_ids": ["a0000000-0000-0000-0000-000000000001"],
                    },
                ],
            )
            ds = load_dataset(cp, cs)
            assert len(ds.corpus) == 2
            assert len(ds.cases) == 1

    def test_duplicate_chunk_id(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cp = Path(td) / "corpus.jsonl"
            cs = Path(td) / "cases.jsonl"
            _write_jsonl(
                cp,
                [
                    {
                        "project_id": "00000000-0000-0000-0000-000000000001",
                        "document_id": "10000000-0000-0000-0000-000000000001",
                        "document_version_id": "11000000-0000-0000-0000-000000000001",
                        "chunk_id": "a0000000-0000-0000-0000-000000000001",
                        "chunk_index": 0,
                        "text": "c1",
                        "source_type": "paragraph",
                    },
                    {
                        "project_id": "00000000-0000-0000-0000-000000000002",
                        "document_id": "20000000-0000-0000-0000-000000000001",
                        "document_version_id": "21000000-0000-0000-0000-000000000001",
                        "chunk_id": "a0000000-0000-0000-0000-000000000001",
                        "chunk_index": 0,
                        "text": "c2",
                        "source_type": "paragraph",
                    },
                ],
            )
            _write_jsonl(
                cs,
                [
                    {
                        "case_id": "case_001",
                        "project_id": "00000000-0000-0000-0000-000000000001",
                        "query": "q",
                        "relevant_chunk_ids": ["a0000000-0000-0000-0000-000000000001"],
                    },
                ],
            )
            with pytest.raises(ValueError, match="重复"):
                load_dataset(cp, cs)

    def test_duplicate_case_id(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cp = Path(td) / "corpus.jsonl"
            cs = Path(td) / "cases.jsonl"
            _write_jsonl(
                cp,
                [
                    {
                        "project_id": "00000000-0000-0000-0000-000000000001",
                        "document_id": "10000000-0000-0000-0000-000000000001",
                        "document_version_id": "11000000-0000-0000-0000-000000000001",
                        "chunk_id": "a0000000-0000-0000-0000-000000000001",
                        "chunk_index": 0,
                        "text": "c1",
                        "source_type": "paragraph",
                    },
                    {
                        "project_id": "00000000-0000-0000-0000-000000000002",
                        "document_id": "20000000-0000-0000-0000-000000000001",
                        "document_version_id": "21000000-0000-0000-0000-000000000001",
                        "chunk_id": "b0000000-0000-0000-0000-000000000001",
                        "chunk_index": 0,
                        "text": "c2",
                        "source_type": "paragraph",
                    },
                ],
            )
            _write_jsonl(
                cs,
                [
                    {
                        "case_id": "dup",
                        "project_id": "00000000-0000-0000-0000-000000000001",
                        "query": "q1",
                        "relevant_chunk_ids": ["a0000000-0000-0000-0000-000000000001"],
                    },
                    {
                        "case_id": "dup",
                        "project_id": "00000000-0000-0000-0000-000000000001",
                        "query": "q2",
                        "relevant_chunk_ids": ["a0000000-0000-0000-0000-000000000001"],
                    },
                ],
            )
            with pytest.raises(ValueError, match="重复"):
                load_dataset(cp, cs)

    def test_unknown_relevant_chunk(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cp = Path(td) / "corpus.jsonl"
            cs = Path(td) / "cases.jsonl"
            _write_jsonl(
                cp,
                [
                    {
                        "project_id": "00000000-0000-0000-0000-000000000001",
                        "document_id": "10000000-0000-0000-0000-000000000001",
                        "document_version_id": "11000000-0000-0000-0000-000000000001",
                        "chunk_id": "a0000000-0000-0000-0000-000000000001",
                        "chunk_index": 0,
                        "text": "c1",
                        "source_type": "paragraph",
                    },
                    {
                        "project_id": "00000000-0000-0000-0000-000000000002",
                        "document_id": "20000000-0000-0000-0000-000000000001",
                        "document_version_id": "21000000-0000-0000-0000-000000000001",
                        "chunk_id": "b0000000-0000-0000-0000-000000000001",
                        "chunk_index": 0,
                        "text": "c2",
                        "source_type": "paragraph",
                    },
                ],
            )
            _write_jsonl(
                cs,
                [
                    {
                        "case_id": "case_001",
                        "project_id": "00000000-0000-0000-0000-000000000001",
                        "query": "q",
                        "relevant_chunk_ids": ["dead0000-0000-0000-0000-000000000001"],
                    },
                ],
            )
            with pytest.raises(ValueError, match="不存在"):
                load_dataset(cp, cs)

    def test_cross_project_relevant(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cp = Path(td) / "corpus.jsonl"
            cs = Path(td) / "cases.jsonl"
            _write_jsonl(
                cp,
                [
                    {
                        "project_id": "00000000-0000-0000-0000-000000000001",
                        "document_id": "10000000-0000-0000-0000-000000000001",
                        "document_version_id": "11000000-0000-0000-0000-000000000001",
                        "chunk_id": "a0000000-0000-0000-0000-000000000001",
                        "chunk_index": 0,
                        "text": "c1",
                        "source_type": "paragraph",
                    },
                    {
                        "project_id": "00000000-0000-0000-0000-000000000002",
                        "document_id": "20000000-0000-0000-0000-000000000001",
                        "document_version_id": "21000000-0000-0000-0000-000000000001",
                        "chunk_id": "b0000000-0000-0000-0000-000000000001",
                        "chunk_index": 0,
                        "text": "c2",
                        "source_type": "paragraph",
                    },
                ],
            )
            _write_jsonl(
                cs,
                [
                    {
                        "case_id": "case_001",
                        "project_id": "00000000-0000-0000-0000-000000000001",
                        "query": "q",
                        "relevant_chunk_ids": ["b0000000-0000-0000-0000-000000000001"],
                    },
                ],
            )
            with pytest.raises(ValueError, match="project_id"):
                load_dataset(cp, cs)

    def test_malformed_json_reports_line(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cp = Path(td) / "corpus.jsonl"
            cs = Path(td) / "cases.jsonl"
            _write_jsonl(
                cp,
                [
                    {
                        "project_id": "00000000-0000-0000-0000-000000000001",
                        "document_id": "10000000-0000-0000-0000-000000000001",
                        "document_version_id": "11000000-0000-0000-0000-000000000001",
                        "chunk_id": "a0000000-0000-0000-0000-000000000001",
                        "chunk_index": 0,
                        "text": "c1",
                        "source_type": "paragraph",
                    },
                    {
                        "project_id": "00000000-0000-0000-0000-000000000002",
                        "document_id": "20000000-0000-0000-0000-000000000001",
                        "document_version_id": "21000000-0000-0000-0000-000000000001",
                        "chunk_id": "b0000000-0000-0000-0000-000000000001",
                        "chunk_index": 0,
                        "text": "c2",
                        "source_type": "paragraph",
                    },
                ],
            )
            cs.write_text("not json\n", encoding="utf-8")
            with pytest.raises(ValueError, match="第 1 行"):
                load_dataset(cp, cs)
