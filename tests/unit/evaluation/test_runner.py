"""Evaluation runner 单元测试。"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from uuid import UUID

import pytest

# Runner 模块路径
from evals.run_evals import (
    _parse_ks,
    build_evaluation_report,
    load_predictions,
    validate_prediction_coverage,
)
from reqpilot.application.ingestion.models import make_chunk_id
from reqpilot.evaluation.dataset import RetrievalPredictionRecord

PID1 = UUID("00000000-0000-0000-0000-000000000001")
PID2 = UUID("00000000-0000-0000-0000-000000000002")
DID1 = UUID("10000000-0000-0000-0000-000000000001")
DID2 = UUID("20000000-0000-0000-0000-000000000001")
VID1 = UUID("11000000-0000-0000-0000-000000000001")
VID2 = UUID("21000000-0000-0000-0000-000000000001")
CID1 = make_chunk_id(VID1, 0)
CID2 = make_chunk_id(VID1, 1)
CID3 = make_chunk_id(VID2, 0)


def _write_jsonl(path: Path, records: list[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")


def _make_temp_dataset(tmpdir: str) -> tuple[Path, Path]:
    cp = Path(tmpdir) / "corpus.jsonl"
    cs = Path(tmpdir) / "cases.jsonl"
    _write_jsonl(
        cp,
        [
            {
                "project_id": str(PID1),
                "document_id": str(DID1),
                "document_version_id": str(VID1),
                "chunk_id": str(CID1),
                "chunk_index": 0,
                "text": "chunk 1 text",
                "source_type": "paragraph",
            },
            {
                "project_id": str(PID2),
                "document_id": str(DID2),
                "document_version_id": str(VID2),
                "chunk_id": str(CID3),
                "chunk_index": 0,
                "text": "chunk 2 text",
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
                "query": "test query",
                "relevant_chunk_ids": [str(CID1)],
            },
        ],
    )
    return cp, cs


# ================================================================== #
# _parse_ks
# ================================================================== #


class TestParseKs:
    def test_default(self) -> None:
        assert _parse_ks(None) == [5, 10]

    def test_empty_list_defaults(self) -> None:
        assert _parse_ks([]) == [5, 10]

    def test_custom_single(self) -> None:
        assert _parse_ks([3]) == [3]

    def test_dedupe_and_sort(self) -> None:
        assert _parse_ks([10, 5, 10, 5]) == [5, 10]

    def test_zero_rejected(self) -> None:
        with pytest.raises(ValueError, match="> 0"):
            _parse_ks([0])

    def test_negative_rejected(self) -> None:
        with pytest.raises(ValueError, match="> 0"):
            _parse_ks([-1])

    def test_bool_rejected(self) -> None:
        with pytest.raises(ValueError, match="bool"):
            _parse_ks([True])  # type: ignore[list-item]


# ================================================================== #
# load_predictions
# ================================================================== #


class TestLoadPredictions:
    def test_valid(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "pred.jsonl"
            _write_jsonl(p, [{"case_id": "case_001", "predicted_chunk_ids": [str(CID1)]}])
            recs = load_predictions(p)
            assert len(recs) == 1

    def test_empty_file_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "pred.jsonl"
            p.write_text("", encoding="utf-8")
            with pytest.raises(ValueError, match="不能为空"):
                load_predictions(p)

    def test_duplicate_case_id_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "pred.jsonl"
            _write_jsonl(
                p,
                [
                    {"case_id": "dup", "predicted_chunk_ids": [str(CID1)]},
                    {"case_id": "dup", "predicted_chunk_ids": [str(CID2)]},
                ],
            )
            with pytest.raises(ValueError, match="重复"):
                load_predictions(p)

    def test_duplicate_predicted_ids_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "pred.jsonl"
            _write_jsonl(p, [{"case_id": "c1", "predicted_chunk_ids": [str(CID1), str(CID1)]}])
            with pytest.raises(ValueError, match="重复"):
                load_predictions(p)

    def test_malformed_json_reports_line(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "pred.jsonl"
            p.write_text("not json\n", encoding="utf-8")
            with pytest.raises(ValueError, match="第 1 行"):
                load_predictions(p)

    def test_not_a_dict_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "pred.jsonl"
            p.write_text("[1, 2, 3]\n", encoding="utf-8")
            with pytest.raises(ValueError, match="JSON 对象"):
                load_predictions(p)

    def test_file_not_found(self) -> None:
        with pytest.raises(FileNotFoundError):
            load_predictions(Path("/nonexistent/pred.jsonl"))


# ================================================================== #
# validate_prediction_coverage
# ================================================================== #


class TestValidatePredictionCoverage:
    def test_valid(self) -> None:
        preds = [RetrievalPredictionRecord(case_id="c1", predicted_chunk_ids=(CID1,))]
        validate_prediction_coverage(["c1"], preds)  # 不抛异常

    def test_missing_case_rejected(self) -> None:
        preds = [RetrievalPredictionRecord(case_id="c1", predicted_chunk_ids=(CID1,))]
        with pytest.raises(ValueError, match="缺失"):
            validate_prediction_coverage(["c1", "c2"], preds)

    def test_extra_case_rejected(self) -> None:
        preds = [
            RetrievalPredictionRecord(case_id="c1", predicted_chunk_ids=(CID1,)),
            RetrievalPredictionRecord(case_id="c2", predicted_chunk_ids=(CID2,)),
        ]
        with pytest.raises(ValueError, match="多余"):
            validate_prediction_coverage(["c1"], preds)


# ================================================================== #
# build_evaluation_report
# ================================================================== #


class TestBuildEvaluationReport:
    def test_valid(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cp, cs = _make_temp_dataset(td)
            pp = Path(td) / "pred.jsonl"
            _write_jsonl(pp, [{"case_id": "case_001", "predicted_chunk_ids": [str(CID1)]}])
            report = build_evaluation_report((str(cp), str(cs)), str(pp), [5])
            assert report["case_count"] == 1
            assert report["corpus_count"] == 2
            assert report["real_model_used"] is False
            assert report["thresholds_enforced"] is False
            assert "pipeline_mode" in report
            assert "chunk 1 text" not in json.dumps(report)  # 不包含 chunk 全文

    def test_stable_key_order(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cp, cs = _make_temp_dataset(td)
            pp = Path(td) / "pred.jsonl"
            _write_jsonl(pp, [{"case_id": "case_001", "predicted_chunk_ids": [str(CID1)]}])
            r1 = build_evaluation_report((str(cp), str(cs)), str(pp), [5])
            r2 = build_evaluation_report((str(cp), str(cs)), str(pp), [5])
            # 忽略 generated_at
            r1_no_time = {k: v for k, v in r1.items() if k != "generated_at"}
            r2_no_time = {k: v for k, v in r2.items() if k != "generated_at"}
            assert json.dumps(r1_no_time, sort_keys=True) == json.dumps(r2_no_time, sort_keys=True)

    def test_no_chunk_text_in_report(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cp, cs = _make_temp_dataset(td)
            pp = Path(td) / "pred.jsonl"
            _write_jsonl(pp, [{"case_id": "case_001", "predicted_chunk_ids": [str(CID1)]}])
            report = build_evaluation_report((str(cp), str(cs)), str(pp), [5])
            report_str = json.dumps(report)
            # 报告不应包含 chunk 文本
            assert "chunk 1 text" not in report_str
