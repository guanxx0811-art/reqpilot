"""Evaluation dataset loader 单元测试。"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from uuid import UUID

import pytest

from reqpilot.application.ingestion.models import make_chunk_id
from reqpilot.evaluation.dataset import (
    RetrievalCorpusRecord,
    RetrievalEvaluationCase,
    RetrievalPredictionRecord,
    load_dataset,
)

# 固定 UUID 用于测试
PID1 = UUID("00000000-0000-0000-0000-000000000001")
PID2 = UUID("00000000-0000-0000-0000-000000000002")
DID1 = UUID("10000000-0000-0000-0000-000000000001")
DID2 = UUID("20000000-0000-0000-0000-000000000001")
VID1 = UUID("11000000-0000-0000-0000-000000000001")
VID2 = UUID("21000000-0000-0000-0000-000000000001")
CID1 = make_chunk_id(VID1, 0)
CID2 = make_chunk_id(VID2, 0)


def _write_jsonl(path: Path, records: list[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")


class TestCorpusRecord:
    def test_valid(self) -> None:
        r = RetrievalCorpusRecord(
            project_id=PID1,
            document_id=DID1,
            document_version_id=VID1,
            chunk_id=CID1,
            chunk_index=0,
            text="hello",
            source_type="paragraph",
        )
        assert r.text == "hello"


class TestCaseRecord:
    def test_valid(self) -> None:
        r = RetrievalEvaluationCase(
            case_id="case_001",
            project_id=PID1,
            query="test",
            relevant_chunk_ids=(CID1,),
        )
        assert r.case_id == "case_001"


class TestPredictionRecord:
    def test_valid(self) -> None:
        r = RetrievalPredictionRecord(
            case_id="case_001",
            predicted_chunk_ids=(CID1,),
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
                        "project_id": str(PID1),
                        "document_id": str(DID1),
                        "document_version_id": str(VID1),
                        "chunk_id": str(CID1),
                        "chunk_index": 0,
                        "text": "c1",
                        "source_type": "paragraph",
                    },
                    {
                        "project_id": str(PID2),
                        "document_id": str(DID2),
                        "document_version_id": str(VID2),
                        "chunk_id": str(CID2),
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
                        "project_id": str(PID1),
                        "query": "q1",
                        "relevant_chunk_ids": [str(CID1)],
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
                        "project_id": str(PID1),
                        "document_id": str(DID1),
                        "document_version_id": str(VID1),
                        "chunk_id": str(CID1),
                        "chunk_index": 0,
                        "text": "c1",
                        "source_type": "paragraph",
                    },
                    {
                        "project_id": str(PID2),
                        "document_id": str(DID2),
                        "document_version_id": str(VID1),
                        "chunk_id": str(CID1),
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
                        "project_id": str(PID1),
                        "query": "q",
                        "relevant_chunk_ids": [str(CID1)],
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
                        "project_id": str(PID1),
                        "document_id": str(DID1),
                        "document_version_id": str(VID1),
                        "chunk_id": str(CID1),
                        "chunk_index": 0,
                        "text": "c1",
                        "source_type": "paragraph",
                    },
                    {
                        "project_id": str(PID2),
                        "document_id": str(DID2),
                        "document_version_id": str(VID2),
                        "chunk_id": str(CID2),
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
                        "project_id": str(PID1),
                        "query": "q1",
                        "relevant_chunk_ids": [str(CID1)],
                    },
                    {
                        "case_id": "dup",
                        "project_id": str(PID1),
                        "query": "q2",
                        "relevant_chunk_ids": [str(CID1)],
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
                        "project_id": str(PID1),
                        "document_id": str(DID1),
                        "document_version_id": str(VID1),
                        "chunk_id": str(CID1),
                        "chunk_index": 0,
                        "text": "c1",
                        "source_type": "paragraph",
                    },
                    {
                        "project_id": str(PID2),
                        "document_id": str(DID2),
                        "document_version_id": str(VID2),
                        "chunk_id": str(CID2),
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
                        "project_id": str(PID1),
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
                        "project_id": str(PID1),
                        "document_id": str(DID1),
                        "document_version_id": str(VID1),
                        "chunk_id": str(CID1),
                        "chunk_index": 0,
                        "text": "c1",
                        "source_type": "paragraph",
                    },
                    {
                        "project_id": str(PID2),
                        "document_id": str(DID2),
                        "document_version_id": str(VID2),
                        "chunk_id": str(CID2),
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
                        "project_id": str(PID1),
                        "query": "q",
                        "relevant_chunk_ids": [str(CID2)],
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
                        "project_id": str(PID1),
                        "document_id": str(DID1),
                        "document_version_id": str(VID1),
                        "chunk_id": str(CID1),
                        "chunk_index": 0,
                        "text": "c1",
                        "source_type": "paragraph",
                    },
                    {
                        "project_id": str(PID2),
                        "document_id": str(DID2),
                        "document_version_id": str(VID2),
                        "chunk_id": str(CID2),
                        "chunk_index": 0,
                        "text": "c2",
                        "source_type": "paragraph",
                    },
                ],
            )
            cs.write_text("not json\n", encoding="utf-8")
            with pytest.raises(ValueError, match="第 1 行"):
                load_dataset(cp, cs)
