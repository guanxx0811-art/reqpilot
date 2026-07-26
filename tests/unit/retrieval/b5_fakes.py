"""Phase 3 B5 测试 fake gateway、fake service 与公共 helper。"""

from __future__ import annotations

from uuid import UUID, uuid4

from reqpilot.domain.errors import (
    ModelAuthenticationError,
    ModelConfigurationError,
    ModelProtocolError,
    ModelRateLimitError,
    ModelTransientError,
)
from reqpilot.domain.retrieval import RerankScore, ScoredChunk


def _scored(
    chunk_id: UUID | None = None,
    project_id: UUID | None = None,
    text: str = "hello world",
    score: float = 0.02,
    **overrides: object,
) -> ScoredChunk:
    defaults: dict[str, object] = {
        "project_id": project_id or uuid4(),
        "document_id": uuid4(),
        "document_version_id": uuid4(),
        "chunk_id": chunk_id or uuid4(),
        "chunk_index": 0,
        "text": text,
        "source_type": "paragraph",
        "char_count": len(text),
        "score": score,
    }
    defaults.update({k: v for k, v in overrides.items() if v is not None})
    return ScoredChunk(**defaults)  # type: ignore[arg-type]


# ================================================================== #
# FakeQueryRewriteGateway
# ================================================================== #


class FakeQueryRewriteGateway:
    """确定性 fake QueryRewriteGateway。"""

    def __init__(
        self,
        *,
        result: str | None = None,
        fail_transient: bool = False,
        fail_protocol: bool = False,
        fail_auth: bool = False,
        fail_config: bool = False,
        fail_rate_limit: bool = False,
    ) -> None:
        self.result = result
        self.fail_transient = fail_transient
        self.fail_protocol = fail_protocol
        self.fail_auth = fail_auth
        self.fail_config = fail_config
        self.fail_rate_limit = fail_rate_limit
        self.calls: list[str] = []

    def rewrite_query(self, text: str) -> str:
        self.calls.append(text)
        if self.fail_transient:
            raise ModelTransientError("fake transient")
        if self.fail_protocol:
            raise ModelProtocolError("fake protocol")
        if self.fail_auth:
            raise ModelAuthenticationError("fake auth")
        if self.fail_config:
            raise ModelConfigurationError("fake config")
        if self.fail_rate_limit:
            raise ModelRateLimitError("fake rate limit")
        if self.result is not None:
            return self.result
        # 默认行为：大幅改善原查询
        return f"optimized: {text}"


# ================================================================== #
# FakeRerankGateway
# ================================================================== #


class FakeRerankGateway:
    """确定性 fake RerankGateway，可配置各种异常与损坏场景。"""

    def __init__(
        self,
        *,
        scores: list[float] | None = None,
        fail_transient: bool = False,
        fail_protocol: bool = False,
        fail_auth: bool = False,
        fail_config: bool = False,
        fail_rate_limit: bool = False,
        # 损坏场景
        duplicate_index: bool = False,
        missing_index: bool = False,
        unknown_index: bool = False,
        invalid_score: bool = False,
    ) -> None:
        self._scores = scores
        self.fail_transient = fail_transient
        self.fail_protocol = fail_protocol
        self.fail_auth = fail_auth
        self.fail_config = fail_config
        self.fail_rate_limit = fail_rate_limit
        self.duplicate_index = duplicate_index
        self.missing_index = missing_index
        self.unknown_index = unknown_index
        self.invalid_score = invalid_score
        self.calls: list[tuple[str, list[str]]] = []

    def rerank(self, query: str, documents: list[str]) -> list[RerankScore]:
        self.calls.append((query, list(documents)))
        if self.fail_transient:
            raise ModelTransientError("fake transient")
        if self.fail_protocol:
            raise ModelProtocolError("fake protocol")
        if self.fail_auth:
            raise ModelAuthenticationError("fake auth")
        if self.fail_config:
            raise ModelConfigurationError("fake config")
        if self.fail_rate_limit:
            raise ModelRateLimitError("fake rate limit")

        n = len(documents)
        if self.duplicate_index:
            return [RerankScore(index=0, relevance_score=0.9) for _ in range(n)]
        if self.missing_index:
            return [RerankScore(index=i, relevance_score=0.5) for i in range(n - 1)]
        if self.unknown_index:
            return [RerankScore(index=i + n, relevance_score=0.5) for i in range(n)]
        if self.invalid_score:
            return [RerankScore(index=i, relevance_score=float("nan")) for i in range(n)]

        if self._scores is not None:
            return [RerankScore(index=i, relevance_score=s) for i, s in enumerate(self._scores)]

        # 默认：逆序分数
        return [RerankScore(index=i, relevance_score=1.0 - i * 0.1) for i in range(n)]
