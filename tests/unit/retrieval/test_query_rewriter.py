"""QueryRewriter 单元测试。"""

from __future__ import annotations

import pytest

from reqpilot.application.retrieval.query_rewriter import QueryRewriter
from reqpilot.domain.errors import (
    ModelAuthenticationError,
    ModelProtocolError,
    ModelTransientError,
)
from tests.unit.retrieval.b5_fakes import FakeQueryRewriteGateway


class TestQueryRewriter:
    def test_normal_rewrite(self) -> None:
        fgw = FakeQueryRewriteGateway(result="better query")
        rewriter = QueryRewriter(fgw)
        result = rewriter.rewrite("original query")
        assert result == "better query"
        assert fgw.calls == ["original query"]

    def test_gateway_called_with_exact_input(self) -> None:
        fgw = FakeQueryRewriteGateway()
        rewriter = QueryRewriter(fgw)
        rewriter.rewrite("hello world")
        assert fgw.calls == ["hello world"]

    def test_transient_error_propagates(self) -> None:
        fgw = FakeQueryRewriteGateway(fail_transient=True)
        rewriter = QueryRewriter(fgw)
        with pytest.raises(ModelTransientError):
            rewriter.rewrite("test")

    def test_protocol_error_propagates(self) -> None:
        fgw = FakeQueryRewriteGateway(fail_protocol=True)
        rewriter = QueryRewriter(fgw)
        with pytest.raises(ModelProtocolError):
            rewriter.rewrite("test")

    def test_auth_error_propagates(self) -> None:
        fgw = FakeQueryRewriteGateway(fail_auth=True)
        rewriter = QueryRewriter(fgw)
        with pytest.raises(ModelAuthenticationError):
            rewriter.rewrite("test")
