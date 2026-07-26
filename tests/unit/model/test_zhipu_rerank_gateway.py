"""ZhipuRerankGateway 单元测试——mock transport，无真实网络。"""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from reqpilot.domain.errors import (
    ModelAuthenticationError,
    ModelGatewayError,
    ModelProtocolError,
    ModelRateLimitError,
    ModelTransientError,
    RerankInputLimitError,
)
from reqpilot.infrastructure.model.zhipu_rerank_gateway import ZhipuRerankGateway


class _FakeResp:
    def __init__(
        self,
        *,
        status_code: int = 200,
        json_data: dict[str, object] | None = None,
        json_error: bool = False,
    ) -> None:
        self.status_code = status_code
        self._json_data = json_data
        self._json_error = json_error

    def json(self) -> object:
        if self._json_error or self._json_data is None:
            raise ValueError("invalid json")
        return self._json_data


def _client_class(responder: Callable[..., _FakeResp]) -> type:
    class _Client:
        def __init__(self, **kwargs: object) -> None:
            pass

        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

        def post(self, url: str, **kwargs: object) -> _FakeResp:
            return responder(url, kwargs)

    return _Client


def _gateway(**overrides: object) -> ZhipuRerankGateway:
    defaults: dict[str, object] = {
        "endpoint": "https://api.test/v4/rerank",
        "api_key": "test-key-123",
        "model": "rerank",
        "timeout": 5.0,
        "max_retries": 0,
        "sleeper": lambda s: None,
    }
    defaults.update({k: v for k, v in overrides.items() if v is not None})
    return ZhipuRerankGateway(**defaults)  # type: ignore[arg-type]


# ================================================================== #
# Normal
# ================================================================== #


def test_rerank_url(monkeypatch: pytest.MonkeyPatch) -> None:
    urls: list[str] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        urls.append(url)
        return _FakeResp(json_data={"results": [{"index": 0, "relevance_score": 0.95}]})

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    _gateway().rerank("query", ["doc1"])
    assert urls[0] == "https://api.test/v4/rerank"


def test_request_params(monkeypatch: pytest.MonkeyPatch) -> None:
    bodies: list[dict] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        bodies.append(kw["json"])
        return _FakeResp(json_data={"results": [{"index": 0, "relevance_score": 0.8}]})

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    _gateway().rerank("my query", ["doc a"])
    b = bodies[0]
    assert b["model"] == "rerank"
    assert b["query"] == "my query"
    assert b["documents"] == ["doc a"]
    assert b["top_n"] == 0
    assert b["return_documents"] is False


def test_out_of_order_response_mapped(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(
            json_data={
                "results": [
                    {"index": 1, "relevance_score": 0.6},
                    {"index": 0, "relevance_score": 0.9},
                ]
            }
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    results = _gateway().rerank("q", ["d0", "d1"])
    assert results[0].index == 0
    assert results[0].relevance_score == 0.9


# ================================================================== #
# 防御性校验 → RerankInputLimitError（不发 HTTP）
# ================================================================== #


def test_query_too_long_no_http(monkeypatch: pytest.MonkeyPatch) -> None:
    """超长 query 不创建 HTTP client，直接抛 RerankInputLimitError。"""
    called = [False]

    def responder(url: str, kw: dict) -> _FakeResp:
        called[0] = True
        return _FakeResp()

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(RerankInputLimitError, match="query 超长"):
        _gateway(max_query_chars=5).rerank("x" * 10, ["doc"])
    assert not called[0]


def test_docs_too_many_no_http(monkeypatch: pytest.MonkeyPatch) -> None:
    called = [False]

    def responder(url: str, kw: dict) -> _FakeResp:
        called[0] = True
        return _FakeResp()

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(RerankInputLimitError, match="数量超限"):
        _gateway(max_documents=1).rerank("q", ["a", "b"])
    assert not called[0]


def test_doc_too_long_no_http(monkeypatch: pytest.MonkeyPatch) -> None:
    called = [False]

    def responder(url: str, kw: dict) -> _FakeResp:
        called[0] = True
        return _FakeResp()

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(RerankInputLimitError, match="超长"):
        _gateway(max_document_chars=5).rerank("q", ["x" * 10])
    assert not called[0]


def test_empty_document_no_http(monkeypatch: pytest.MonkeyPatch) -> None:
    called = [False]

    def responder(url: str, kw: dict) -> _FakeResp:
        called[0] = True
        return _FakeResp()

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(RerankInputLimitError, match="空白"):
        _gateway().rerank("q", ["   "])
    assert not called[0]


# ================================================================== #
# Protocol errors → ModelProtocolError
# ================================================================== #


def test_duplicate_index(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx,
        "Client",
        _client_class(
            lambda u, k: _FakeResp(
                json_data={
                    "results": [
                        {"index": 0, "relevance_score": 0.5},
                        {"index": 0, "relevance_score": 0.5},
                    ]
                }
            )
        ),
    )
    with pytest.raises(ModelProtocolError, match="重复"):
        _gateway().rerank("q", ["a", "b"])


def test_missing_index(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx,
        "Client",
        _client_class(
            lambda u, k: _FakeResp(json_data={"results": [{"index": 0, "relevance_score": 0.5}]})
        ),
    )
    with pytest.raises(ModelProtocolError):
        _gateway().rerank("q", ["a", "b"])


def test_nan_score(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx,
        "Client",
        _client_class(
            lambda u, k: _FakeResp(
                json_data={"results": [{"index": 0, "relevance_score": float("nan")}]}
            )
        ),
    )
    with pytest.raises(ModelProtocolError, match="非有限"):
        _gateway().rerank("q", ["a"])


# ================================================================== #
# HTTP errors
# ================================================================== #


def test_401(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(status_code=401)))
    with pytest.raises(ModelAuthenticationError):
        _gateway().rerank("q", ["a"])


def test_302_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(status_code=302)))
    with pytest.raises(ModelGatewayError):
        _gateway().rerank("q", ["a"])


def test_400_no_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=400)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelGatewayError):
        _gateway(max_retries=2).rerank("q", ["a"])
    assert count[0] == 1


def test_500_retry_count(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=500)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelTransientError):
        _gateway(max_retries=2).rerank("q", ["a"])
    assert count[0] == 3


def test_429_retry_count(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=429)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelRateLimitError):
        _gateway(max_retries=2).rerank("q", ["a"])
    assert count[0] == 3


def test_timeout_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelTransientError):
        _gateway(max_retries=1).rerank("q", ["a"])
    assert count[0] == 2


def test_max_retries_0_one_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=500)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelTransientError):
        _gateway(max_retries=0).rerank("q", ["a"])
    assert count[0] == 1


def test_max_retries_5_no_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    """max_retries=5 → 总尝试 6 次，不存在隐藏 cap。"""
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=500)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelTransientError):
        _gateway(max_retries=5).rerank("q", ["a"])
    assert count[0] == 6


def test_sleeper_called_per_retry_not_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(status_code=500)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelTransientError):
        _gateway(max_retries=2, sleeper=lambda s: slept.append(s)).rerank("q", ["a"])
    assert len(slept) == 2


def test_key_not_in_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(status_code=500)))
    with pytest.raises(ModelTransientError) as exc:
        _gateway(api_key="secret-xyz-456").rerank("q", ["a"])
    assert "secret-xyz-456" not in str(exc.value)
    assert "secret-xyz-456" not in repr(exc.value)
