"""Mapper degradation fail-closed 与 project isolation 测试。"""

from __future__ import annotations

from uuid import UUID

import pytest

from apps.api.routers.retrieval_mapper import _DEGRADATION_MAP, map_orchestrated_result
from reqpilot.domain.errors import RetrievalSchemaError
from reqpilot.domain.retrieval import DegradationCode, OrchestratedRetrievalResult


class TestDegradationMapCoverage:
    def test_all_codes_mapped(self) -> None:
        assert set(_DEGRADATION_MAP) == set(DegradationCode), (
            f"missing: {set(DegradationCode) - set(_DEGRADATION_MAP)}, "
            f"extra: {set(_DEGRADATION_MAP) - set(DegradationCode)}"
        )


class TestCrossProjectEvidence:
    def test_raises_retrieval_schema_error(self) -> None:
        """跨 project Evidence → RetrievalSchemaError，非 ValidationError。"""
        from reqpilot.domain.retrieval import EvidenceCandidate, ScoredChunk

        pid = UUID("00000000-0000-0000-0000-000000000001")
        cross_pid = UUID("00000000-0000-0000-0000-000000000099")
        cross_chunk = ScoredChunk(
            project_id=cross_pid,
            document_id=UUID("10000000-0000-0000-0000-000000000001"),
            document_version_id=UUID("11000000-0000-0000-0000-000000000001"),
            chunk_id=UUID("a0000000-0000-0000-0000-000000000001"),
            chunk_index=0,
            text="test",
            source_type="paragraph",
            char_count=4,
            score=0.5,
        )
        result = OrchestratedRetrievalResult(
            original_query="test",
            effective_query="test",
            rewrite_applied=True,
            rerank_applied=True,
            degradations=(),
            evidence=(EvidenceCandidate(chunk=cross_chunk, reference="ref"),),
            reranked_chunks=(),
        )
        with pytest.raises(RetrievalSchemaError, match="project_id"):
            map_orchestrated_result(pid, result)


class TestDegradationOrder:
    def test_order_preserved(self) -> None:
        """验证 degradation 顺序保持不变。"""
        from reqpilot.domain.retrieval import EvidenceCandidate, ScoredChunk

        pid = UUID("00000000-0000-0000-0000-000000000001")
        chunk = ScoredChunk(
            project_id=pid,
            document_id=UUID("10000000-0000-0000-0000-000000000001"),
            document_version_id=UUID("11000000-0000-0000-0000-000000000001"),
            chunk_id=UUID("a0000000-0000-0000-0000-000000000001"),
            chunk_index=0,
            text="test",
            source_type="paragraph",
            char_count=4,
            score=0.5,
        )
        result = OrchestratedRetrievalResult(
            original_query="test",
            effective_query="test",
            rewrite_applied=False,
            rerank_applied=False,
            degradations=(
                DegradationCode.RERANK_TRANSIENT_FAILURE,
                DegradationCode.QUERY_REWRITE_INVALID_OUTPUT,
            ),
            evidence=(EvidenceCandidate(chunk=chunk, reference="ref"),),
            reranked_chunks=(),
        )
        resp = map_orchestrated_result(pid, result)
        # 顺序必须保持
        assert len(resp.degradations) == 2
        assert resp.degradations[0].value == "RERANK_TRANSIENT_FAILURE"
        assert resp.degradations[1].value == "QUERY_REWRITE_INVALID_OUTPUT"
