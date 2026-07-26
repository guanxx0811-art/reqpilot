"""ZhipuQueryRewriteGateway 单元测试——mock transport，无真实网络。"""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from reqpilot.domain.errors import (
    ModelAuthenticationError,
    ModelGatewayError,
    ModelInvalidOutputError,
    ModelProtocolError,
    ModelRateLimitError,
    ModelTransientError,
)
from reqpilot.infrastructure.model.zhipu_query_rewrite_gateway import (
    ZhipuQueryRewriteGateway,
)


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


def _gateway(**overrides: object) -> ZhipuQueryRewriteGateway:
    defaults: dict[str, object] = {
        "endpoint": "https://api.test/v4/chat/completions",
        "api_key": "test-key-123",
        "model": "glm-5.2",
        "timeout": 5.0,
        "max_retries": 0,
        "sleeper": lambda s: None,
    }
    defaults.update({k: v for k, v in overrides.items() if v is not None})
    return ZhipuQueryRewriteGateway(**defaults)  # type: ignore[arg-type]


# ================================================================== #
# Normal
# ================================================================== #


def test_rewrite_url(monkeypatch: pytest.MonkeyPatch) -> None:
    urls: list[str] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        urls.append(url)
        return _FakeResp(
            json_data={"choices": [{"message": {"content": '{"rewritten_query":"ok"}'}}]}
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    _gateway().rewrite_query("test")
    assert urls[0] == "https://api.test/v4/chat/completions"


def test_bearer_header(monkeypatch: pytest.MonkeyPatch) -> None:
    headers_list: list[dict] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        headers_list.append(kw["headers"])
        return _FakeResp(
            json_data={"choices": [{"message": {"content": '{"rewritten_query":"ok"}'}}]}
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    _gateway(api_key="my-secret").rewrite_query("test")
    assert headers_list[0]["Authorization"] == "Bearer my-secret"


def test_request_params(monkeypatch: pytest.MonkeyPatch) -> None:
    bodies: list[dict] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        bodies.append(kw["json"])
        return _FakeResp(
            json_data={"choices": [{"message": {"content": '{"rewritten_query":"ok"}'}}]}
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    _gateway().rewrite_query("test")
    b = bodies[0]
    assert b["model"] == "glm-5.2"
    assert b["stream"] is False
    assert b["thinking"] == {"type": "disabled"}
    assert "request_id" in b


def test_normal_response(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(
            json_data={"choices": [{"message": {"content": '{"rewritten_query":"better search"}'}}]}
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    result = _gateway().rewrite_query("foo")
    assert result == "better search"


# ================================================================== #
# Invalid output → ModelInvalidOutputError
# ================================================================== #


def test_blank_output_raises_invalid_output(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(
            json_data={"choices": [{"message": {"content": '{"rewritten_query":"   "}'}}]}
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelInvalidOutputError, match="空白"):
        _gateway().rewrite_query("test")


def test_over_max_chars_raises_invalid_output(monkeypatch: pytest.MonkeyPatch) -> None:
    long_q = "x" * 5000

    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(
            json_data={"choices": [{"message": {"content": f'{{"rewritten_query":"{long_q}"}}'}}]}
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelInvalidOutputError, match="4096"):
        _gateway().rewrite_query("test")


def test_configured_max_chars_used(monkeypatch: pytest.MonkeyPatch) -> None:
    """write_max_chars=10——10 chars ok，11 chars 触发 invalid output。"""

    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(
            json_data={"choices": [{"message": {"content": '{"rewritten_query":"0123456789a"}'}}]}
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelInvalidOutputError, match="10"):
        _gateway(rewrite_max_chars=10).rewrite_query("test")


# ================================================================== #
# Protocol errors → ModelProtocolError (fail-closed)
# ================================================================== #


def test_invalid_json_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(json_data={"choices": [{"message": {"content": "not JSON"}}]})

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelProtocolError):
        _gateway().rewrite_query("test")


def test_extra_fields_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(
            json_data={
                "choices": [{"message": {"content": '{"rewritten_query":"ok","extra":"bad"}'}}]
            }
        )

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelProtocolError):
        _gateway().rewrite_query("test")


def test_choices_missing_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(json_data={})))
    with pytest.raises(ModelProtocolError):
        _gateway().rewrite_query("test")


def test_choices_empty_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx, "Client", _client_class(lambda u, k: _FakeResp(json_data={"choices": []}))
    )
    with pytest.raises(ModelProtocolError):
        _gateway().rewrite_query("test")


def test_content_not_str_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx,
        "Client",
        _client_class(
            lambda u, k: _FakeResp(json_data={"choices": [{"message": {"content": 123}}]})
        ),
    )
    with pytest.raises(ModelProtocolError):
        _gateway().rewrite_query("test")


# ================================================================== #
# HTTP errors
# ================================================================== #


def test_401_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(status_code=401)))
    with pytest.raises(ModelAuthenticationError):
        _gateway().rewrite_query("test")


def test_400_no_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=400)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelGatewayError):
        _gateway(max_retries=2).rewrite_query("test")
    assert count[0] == 1


def test_302_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=302)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelGatewayError):
        _gateway(max_retries=2).rewrite_query("test")
    assert count[0] == 1


def test_500_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=500)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelTransientError):
        _gateway(max_retries=2).rewrite_query("test")
    assert count[0] == 3


def test_429_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=429)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelRateLimitError):
        _gateway(max_retries=2).rewrite_query("test")
    assert count[0] == 3


def test_timeout_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelTransientError):
        _gateway(max_retries=1).rewrite_query("test")
    assert count[0] == 2


def test_key_not_in_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(status_code=500)))
    with pytest.raises(ModelTransientError) as exc:
        _gateway(api_key="secret-abc-123").rewrite_query("test")
    assert "secret-abc-123" not in str(exc.value)
    assert "secret-abc-123" not in repr(exc.value)


def test_max_retries_0_means_one_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=500)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelTransientError):
        _gateway(max_retries=0).rewrite_query("test")
    assert count[0] == 1


def test_max_retries_5_no_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    """max_retries=5 → 总尝试 6 次，不存在隐藏 cap。"""
    count = [0]

    def responder(url: str, kw: dict) -> _FakeResp:
        count[0] += 1
        return _FakeResp(status_code=500)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelTransientError):
        _gateway(max_retries=5).rewrite_query("test")
    assert count[0] == 6


def test_sleeper_called_per_retry_not_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    """sleeper 调用次数 = max_retries，不是 total_attempts。"""
    slept: list[float] = []

    def responder(url: str, kw: dict) -> _FakeResp:
        return _FakeResp(status_code=500)

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    with pytest.raises(ModelTransientError):
        _gateway(max_retries=2, sleeper=lambda s: slept.append(s)).rewrite_query("test")
    assert len(slept) == 2
