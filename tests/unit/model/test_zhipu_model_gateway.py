"""ZhipuModelGateway HTTP adapter 单元测试——mock transport，无真实网络。"""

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
)
from reqpilot.infrastructure.model.zhipu_model_gateway import ZhipuModelGateway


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


def _client_class(
    responder: Callable[..., _FakeResp],
) -> type:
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


def _gateway(**overrides: object) -> ZhipuModelGateway:
    defaults: dict[str, object] = {
        "chat_endpoint": "https://api.test/v4/chat/completions",
        "rerank_endpoint": "https://api.test/v4/rerank",
        "api_key": "test-key-123",
        "chat_model": "glm-5.2",
        "rerank_model": "rerank",
        "timeout": 5.0,
        "max_retries": 0,
        "sleeper": lambda s: None,
    }
    defaults.update({k: v for k, v in overrides.items() if v is not None})
    return ZhipuModelGateway(**defaults)  # type: ignore[arg-type]


# ================================================================== #
# Query Rewrite — normal
# ================================================================== #


def test_rewrite_chat_url(monkeypatch: pytest.MonkeyPatch) -> None:
    urls: list[str] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        urls.append(url)
        return _FakeResp(
            json_data={"choices": [{"message": {"content": '{"rewritten_query":"ok"}'}}]}
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    _gateway().rewrite_query("test")
    assert urls[0] == "https://api.test/v4/chat/completions"


def test_rewrite_bearer_header(monkeypatch: pytest.MonkeyPatch) -> None:
    headers_list: list[dict] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        headers_list.append(kw["headers"])
        return _FakeResp(
            json_data={"choices": [{"message": {"content": '{"rewritten_query":"ok"}'}}]}
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    _gateway(api_key="my-secret").rewrite_query("test")
    assert headers_list[0]["Authorization"] == "Bearer my-secret"


def test_rewrite_model_in_body(monkeypatch: pytest.MonkeyPatch) -> None:
    bodies: list[dict] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        bodies.append(kw["json"])
        return _FakeResp(
            json_data={"choices": [{"message": {"content": '{"rewritten_query":"ok"}'}}]}
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    _gateway(chat_model="glm-5.2").rewrite_query("test")
    assert bodies[0]["model"] == "glm-5.2"


def test_rewrite_system_and_user_messages(monkeypatch: pytest.MonkeyPatch) -> None:
    bodies: list[dict] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        bodies.append(kw["json"])
        return _FakeResp(
            json_data={"choices": [{"message": {"content": '{"rewritten_query":"ok"}'}}]}
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    _gateway().rewrite_query("my query text")
    msgs = bodies[0]["messages"]
    assert msgs[0]["role"] == "system"
    assert msgs[1]["role"] == "user"
    assert msgs[1]["content"] == "my query text"


def test_rewrite_params(monkeypatch: pytest.MonkeyPatch) -> None:
    bodies: list[dict] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        bodies.append(kw["json"])
        return _FakeResp(
            json_data={"choices": [{"message": {"content": '{"rewritten_query":"ok"}'}}]}
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    _gateway().rewrite_query("test")
    b = bodies[0]
    assert b["stream"] is False
    assert b["thinking"] == {"type": "disabled"}
    assert b["do_sample"] is False
    assert b["response_format"] == {"type": "json_object"}
    assert "request_id" in b


def test_rewrite_normal_response(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(
            json_data={
                "choices": [{"message": {"content": '{"rewritten_query":"better search query"}'}}]
            }
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    result = _gateway().rewrite_query("foo")
    assert result == "better search query"


# ================================================================== #
# Query Rewrite — error responses
# ================================================================== #


def test_rewrite_invalid_json(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(json_data={"choices": [{"message": {"content": "not JSON"}}]})

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelProtocolError):
        _gateway().rewrite_query("test")


def test_rewrite_schema_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(json_data={"choices": [{"message": {"content": '{"wrong_key":"value"}'}}]})

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelProtocolError):
        _gateway().rewrite_query("test")


def test_rewrite_extra_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(
            json_data={
                "choices": [{"message": {"content": '{"rewritten_query":"ok","extra":"bad"}'}}]
            }
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelProtocolError):
        _gateway().rewrite_query("test")


def test_rewrite_blank_output(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(
            json_data={"choices": [{"message": {"content": '{"rewritten_query":"   "}'}}]}
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelProtocolError, match="不能为空白"):
        _gateway().rewrite_query("test")


def test_rewrite_over_4096(monkeypatch: pytest.MonkeyPatch) -> None:
    long_q = "x" * 5000

    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(
            json_data={"choices": [{"message": {"content": f'{{"rewritten_query":"{long_q}"}}'}}]}
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelProtocolError, match="4096"):
        _gateway().rewrite_query("test")


def test_rewrite_choices_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(json_data={})

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelProtocolError):
        _gateway().rewrite_query("test")


def test_rewrite_choices_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(json_data={"choices": []})

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelProtocolError):
        _gateway().rewrite_query("test")


def test_rewrite_content_not_str(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(json_data={"choices": [{"message": {"content": 123}}]})

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelProtocolError):
        _gateway().rewrite_query("test")


# ================================================================== #
# Rerank — normal
# ================================================================== #


def test_rerank_url(monkeypatch: pytest.MonkeyPatch) -> None:
    urls: list[str] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        urls.append(url)
        return _FakeResp(json_data={"results": [{"index": 0, "relevance_score": 0.95}]})

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    _gateway().rerank("query", ["doc1"])
    assert urls[0] == "https://api.test/v4/rerank"


def test_rerank_bearer_header(monkeypatch: pytest.MonkeyPatch) -> None:
    headers_list: list[dict] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        headers_list.append(kw["headers"])
        return _FakeResp(json_data={"results": [{"index": 0, "relevance_score": 0.5}]})

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    _gateway(api_key="rr-key").rerank("q", ["doc"])
    assert headers_list[0]["Authorization"] == "Bearer rr-key"


def test_rerank_model_in_body(monkeypatch: pytest.MonkeyPatch) -> None:
    bodies: list[dict] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        bodies.append(kw["json"])
        return _FakeResp(json_data={"results": [{"index": 0, "relevance_score": 0.5}]})

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    _gateway(rerank_model="rerank").rerank("q", ["doc"])
    assert bodies[0]["model"] == "rerank"


def test_rerank_params(monkeypatch: pytest.MonkeyPatch) -> None:
    bodies: list[dict] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        bodies.append(kw["json"])
        return _FakeResp(
            json_data={
                "results": [
                    {"index": 0, "relevance_score": 0.8},
                    {"index": 1, "relevance_score": 0.6},
                ]
            }
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    _gateway().rerank("my query", ["doc a", "doc b"])
    b = bodies[0]
    assert b["query"] == "my query"
    assert b["documents"] == ["doc a", "doc b"]
    assert b["top_n"] == 0
    assert b["return_documents"] is False
    assert b["return_raw_scores"] is False
    assert "request_id" in b


def test_rerank_normal_results(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(
            json_data={
                "results": [
                    {"index": 0, "relevance_score": 0.99},
                    {"index": 1, "relevance_score": 0.01},
                ]
            }
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    results = _gateway().rerank("q", ["d1", "d2"])
    assert len(results) == 2
    assert results[0].index == 0
    assert results[0].relevance_score == 0.99
    assert results[1].index == 1
    assert results[1].relevance_score == 0.01


def test_rerank_out_of_order_still_mapped(monkeypatch: pytest.MonkeyPatch) -> None:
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
    # 应用层按 index 排序
    assert results[0].index == 0
    assert results[0].relevance_score == 0.9
    assert results[1].index == 1
    assert results[1].relevance_score == 0.6


# ================================================================== #
# Rerank — error responses
# ================================================================== #


def test_rerank_duplicate_index(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(
            json_data={
                "results": [
                    {"index": 0, "relevance_score": 0.5},
                    {"index": 0, "relevance_score": 0.5},
                ]
            }
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelProtocolError, match="重复"):
        _gateway().rerank("q", ["a", "b"])


def test_rerank_missing_index(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(json_data={"results": [{"index": 0, "relevance_score": 0.5}]})

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelProtocolError):
        _gateway().rerank("q", ["a", "b"])


def test_rerank_unknown_index(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(
            json_data={
                "results": [
                    {"index": 2, "relevance_score": 0.5},
                    {"index": 3, "relevance_score": 0.3},
                ]
            }
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelProtocolError):
        _gateway().rerank("q", ["a", "b"])


def test_rerank_nan_score(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(json_data={"results": [{"index": 0, "relevance_score": float("nan")}]})

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelProtocolError, match="非有限"):
        _gateway().rerank("q", ["a"])


def test_rerank_invalid_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(json_error=True)))
    with pytest.raises(ModelProtocolError):
        _gateway().rerank("q", ["a"])


# ================================================================== #
# HTTP errors and retry
# ================================================================== #


def test_rewrite_401(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(status_code=401)))
    with pytest.raises(ModelAuthenticationError):
        _gateway().rewrite_query("test")


def test_rewrite_403(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(status_code=403)))
    with pytest.raises(ModelAuthenticationError):
        _gateway().rewrite_query("test")


def test_rewrite_400_no_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=400)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelGatewayError):
        _gateway(max_retries=2).rewrite_query("test")
    assert count[0] == 1


def test_rewrite_429_no_retry_when_max_0(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=429)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelRateLimitError):
        _gateway(max_retries=0).rewrite_query("test")
    assert count[0] == 1


def test_rewrite_500_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=500)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelTransientError):
        _gateway(max_retries=2).rewrite_query("test")
    # 1 + 2 retries = 3
    assert count[0] == 3


def test_rerank_timeout_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelTransientError):
        _gateway(max_retries=1).rerank("q", ["a"])
    assert count[0] == 2


def test_rerank_connection_error_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        raise httpx.ConnectError("conn")

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelTransientError):
        _gateway(max_retries=1).rerank("q", ["a"])
    assert count[0] == 2


def test_key_not_in_exception_rewrite(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(status_code=500)))
    with pytest.raises(ModelTransientError) as exc:
        _gateway(api_key="secret-abc-123").rewrite_query("test")
    assert "secret-abc-123" not in str(exc.value)
    assert "secret-abc-123" not in repr(exc.value)


def test_key_not_in_exception_rerank(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(status_code=500)))
    with pytest.raises(ModelTransientError) as exc:
        _gateway(api_key="secret-xyz-456").rerank("q", ["a"])
    assert "secret-xyz-456" not in str(exc.value)
    assert "secret-xyz-456" not in repr(exc.value)


def test_sleeper_not_real_wait() -> None:
    """验证 sleeper 可注入，不实际等待。"""
    slept: list[float] = []

    def fake_sleep(s: float) -> None:
        slept.append(s)

    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=500)

    import httpx as _httpx

    # 使用 monkeypatch fixture 需要 pytest，这里用直接 setattr
    original = _httpx.Client

    class _TestClient:
        def __init__(self, **kw: object) -> None:
            pass

        def __enter__(self) -> _TestClient:
            return self

        def __exit__(self, *a: object) -> bool:
            return False

        def post(self, url: str, **kw: object) -> _FakeResp:
            return responder(url, kw)

    _httpx.Client = _TestClient  # type: ignore[assignment]
    try:
        with pytest.raises(ModelTransientError):
            _gateway(max_retries=2, sleeper=fake_sleep).rewrite_query("test")
        assert len(slept) == 2
        assert all(s > 0 for s in slept)
    finally:
        _httpx.Client = original
