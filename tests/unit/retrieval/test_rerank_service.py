"""RerankService 单元测试——含错误分级。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.application.retrieval.rerank_service import RerankService
from reqpilot.domain.errors import (
    ModelAuthenticationError,
    ModelConfigurationError,
    ModelProtocolError,
    ModelTransientError,
    RerankInputLimitError,
    ValidationError,
)
from tests.unit.retrieval.b5_fakes import FakeRerankGateway, _scored


class TestRerankService:
    # --- empty ---

    def test_empty_candidates_returns_empty(self) -> None:
        fgw = FakeRerankGateway()
        svc = RerankService(fgw)
        result = svc.rerank("query", uuid4(), [])
        assert result == []
        assert fgw.calls == []

    # --- project / data integrity → ValidationError (fail-closed) ---

    def test_project_mismatch_rejected(self) -> None:
        pid = uuid4()
        other_pid = uuid4()
        sc = _scored(project_id=other_pid)
        fgw = FakeRerankGateway()
        svc = RerankService(fgw)
        with pytest.raises(ValidationError, match="project_id"):
            svc.rerank("query", pid, [sc])

    def test_duplicate_chunk_id_rejected(self) -> None:
        pid = uuid4()
        cid = uuid4()
        sc1 = _scored(chunk_id=cid, project_id=pid, text="a" * 5)
        sc2 = _scored(chunk_id=cid, project_id=pid, text="b" * 5)
        fgw = FakeRerankGateway()
        svc = RerankService(fgw)
        with pytest.raises(ValidationError, match="重复"):
            svc.rerank("query", pid, [sc1, sc2])

    # --- input limits → RerankInputLimitError (可降级) ---

    def test_query_too_long_raises_input_limit(self) -> None:
        pid = uuid4()
        sc = _scored(project_id=pid)
        fgw = FakeRerankGateway()
        svc = RerankService(fgw, max_query_chars=10)
        with pytest.raises(RerankInputLimitError, match="query 超长"):
            svc.rerank("x" * 11, pid, [sc])

    def test_candidates_over_limit_raises_input_limit(self) -> None:
        pid = uuid4()
        scs = [_scored(project_id=pid, text=f"c{i}") for i in range(3)]
        fgw = FakeRerankGateway()
        svc = RerankService(fgw, max_documents=2)
        with pytest.raises(RerankInputLimitError, match="candidates 数量超限"):
            svc.rerank("query", pid, scs)

    def test_document_too_long_raises_input_limit(self) -> None:
        pid = uuid4()
        sc = _scored(project_id=pid, text="x" * 20)
        fgw = FakeRerankGateway()
        svc = RerankService(fgw, max_document_chars=10)
        with pytest.raises(RerankInputLimitError, match="document 超长"):
            svc.rerank("q", pid, [sc])

    # --- normal ---

    def test_normal_rerank_returns_sorted(self) -> None:
        pid = uuid4()
        sc1 = _scored(project_id=pid, text="a", score=0.02)
        sc2 = _scored(project_id=pid, text="b", score=0.03)
        fgw = FakeRerankGateway()
        svc = RerankService(fgw)
        result = svc.rerank("query", pid, [sc1, sc2])
        assert len(result) == 2
        assert result[0].rerank_score > result[1].rerank_score
        assert result[0].rerank_rank == 1
        assert result[1].rerank_rank == 2

    def test_original_score_preserved(self) -> None:
        pid = uuid4()
        sc = _scored(project_id=pid, score=0.025)
        fgw = FakeRerankGateway(scores=[0.99])
        svc = RerankService(fgw)
        result = svc.rerank("query", pid, [sc])
        assert result[0].chunk.score == 0.025
        assert result[0].rerank_score == 0.99

    def test_stable_sort_same_score(self) -> None:
        pid = uuid4()
        cid_a = uuid4()
        cid_b = uuid4()
        sc_a = _scored(chunk_id=cid_a, project_id=pid, text="a")
        sc_b = _scored(chunk_id=cid_b, project_id=pid, text="b")
        fgw = FakeRerankGateway(scores=[0.5, 0.5])
        svc = RerankService(fgw)
        result = svc.rerank("query", pid, [sc_a, sc_b])
        assert result[0].rerank_score == 0.5
        assert result[1].rerank_score == 0.5
        assert str(result[0].chunk.chunk_id) < str(result[1].chunk.chunk_id)

    def test_only_text_sent_to_gateway(self) -> None:
        pid = uuid4()
        sc = _scored(project_id=pid, text="my document text")
        fgw = FakeRerankGateway()
        svc = RerankService(fgw)
        svc.rerank("my query", pid, [sc])
        assert fgw.calls[0] == ("my query", ["my document text"])

    # --- gateway errors that propagate ---

    def test_transient_error_propagates(self) -> None:
        pid = uuid4()
        sc = _scored(project_id=pid)
        fgw = FakeRerankGateway(fail_transient=True)
        svc = RerankService(fgw)
        with pytest.raises(ModelTransientError):
            svc.rerank("query", pid, [sc])

    def test_auth_error_propagates(self) -> None:
        pid = uuid4()
        sc = _scored(project_id=pid)
        fgw = FakeRerankGateway(fail_auth=True)
        svc = RerankService(fgw)
        with pytest.raises(ModelAuthenticationError):
            svc.rerank("query", pid, [sc])

    def test_config_error_propagates(self) -> None:
        pid = uuid4()
        sc = _scored(project_id=pid)
        fgw = FakeRerankGateway(fail_config=True)
        svc = RerankService(fgw)
        with pytest.raises(ModelConfigurationError):
            svc.rerank("query", pid, [sc])

    # --- response corruption → ModelProtocolError (fail-closed) ---

    def test_duplicate_index_protocol_error(self) -> None:
        pid = uuid4()
        sc1 = _scored(project_id=pid)
        sc2 = _scored(project_id=pid)
        fgw = FakeRerankGateway(duplicate_index=True)
        svc = RerankService(fgw)
        with pytest.raises(ModelProtocolError, match="index 重复"):
            svc.rerank("q", pid, [sc1, sc2])

    def test_missing_index_protocol_error(self) -> None:
        pid = uuid4()
        sc1 = _scored(project_id=pid)
        sc2 = _scored(project_id=pid)
        fgw = FakeRerankGateway(missing_index=True)
        svc = RerankService(fgw)
        with pytest.raises(ModelProtocolError, match="数量不符"):
            svc.rerank("q", pid, [sc1, sc2])

    def test_unknown_index_protocol_error(self) -> None:
        pid = uuid4()
        sc = _scored(project_id=pid)
        fgw = FakeRerankGateway(unknown_index=True)
        svc = RerankService(fgw)
        with pytest.raises(ModelProtocolError, match="不完整"):
            svc.rerank("q", pid, [sc])

    # --- constructor validation ---

    def test_invalid_max_query_chars(self) -> None:
        with pytest.raises(ValueError):
            RerankService(FakeRerankGateway(), max_query_chars=0)

    def test_invalid_max_documents(self) -> None:
        with pytest.raises(ValueError):
            RerankService(FakeRerankGateway(), max_documents=0)

    def test_invalid_max_document_chars(self) -> None:
        with pytest.raises(ValueError):
            RerankService(FakeRerankGateway(), max_document_chars=0)
