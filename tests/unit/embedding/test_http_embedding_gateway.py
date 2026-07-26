"""HttpEmbeddingGateway 单元测试。"""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from reqpilot.domain.errors import EmbeddingError
from reqpilot.infrastructure.embedding.http_embedding_gateway import HttpEmbeddingGateway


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


def _ok_resp(items: list[dict[str, object]]) -> _FakeResp:
    return _FakeResp(json_data={"data": items})


def _client_class(
    responder: Callable[[dict[str, object]], _FakeResp],
    log: list[str] | None = None,
) -> type:
    class _Client:
        def __init__(self, **kwargs: object) -> None:
            if log is not None:
                log.append("init")
            self.posts: list[dict[str, object]] = []

        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

        def post(self, url: str, **kwargs: object) -> _FakeResp:
            self.posts.append({"url": url, **kwargs})
            return responder(kwargs)

    return _Client


def _gateway(**overrides: object) -> HttpEmbeddingGateway:
    defaults: dict[str, object] = {
        "endpoint": "https://example.test/embeddings",
        "api_key": "test-key",
        "dimension": 4,
        "batch_size": 16,
        "timeout": 5.0,
    }
    defaults.update(overrides)
    return HttpEmbeddingGateway(**defaults)  # type: ignore[arg-type]


def test_empty_input_no_request(monkeypatch: pytest.MonkeyPatch) -> None:
    log: list[str] = []
    monkeypatch.setattr(httpx, "Client", _client_class(lambda kw: _ok_resp([]), log=log))
    gw = _gateway()
    assert gw.embed([]) == []
    assert log == []


def test_single_batch_success(monkeypatch: pytest.MonkeyPatch) -> None:
    vec = [0.1, 0.2, 0.3, 0.4]

    def responder(kw: dict[str, object]) -> _FakeResp:
        inputs = kw["json"]["input"]  # type: ignore[index]
        return _ok_resp([{"embedding": vec, "index": i} for i in range(len(inputs))])

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    gw = _gateway()
    out = gw.embed(["a", "b"])
    assert len(out) == 2
    assert all(v == vec for v in out)


def test_batching_over_limit_preserves_order(monkeypatch: pytest.MonkeyPatch) -> None:
    sizes: list[int] = []

    def responder(kw: dict[str, object]) -> _FakeResp:
        inputs = kw["json"]["input"]  # type: ignore[index]
        sizes.append(len(inputs))
        return _ok_resp([{"embedding": [float(inputs[j])], "index": j} for j in range(len(inputs))])

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    gw = _gateway(dimension=1, batch_size=16)
    texts = [str(i) for i in range(17)]
    out = gw.embed(texts)
    assert len(out) == 17
    assert sizes == [16, 1]
    assert [v[0] for v in out] == [float(i) for i in range(17)]


def test_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda kw: _FakeResp(status_code=500)))
    gw = _gateway()
    with pytest.raises(EmbeddingError):
        gw.embed(["a"])


def test_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(kw: dict[str, object]) -> _FakeResp:
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    gw = _gateway()
    with pytest.raises(EmbeddingError):
        gw.embed(["a"])


def test_network_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(kw: dict[str, object]) -> _FakeResp:
        raise httpx.ConnectError("conn")

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    gw = _gateway()
    with pytest.raises(EmbeddingError):
        gw.embed(["a"])


def test_invalid_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda kw: _FakeResp(json_error=True)))
    gw = _gateway()
    with pytest.raises(EmbeddingError):
        gw.embed(["a"])


def test_count_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx,
        "Client",
        _client_class(lambda kw: _ok_resp([{"embedding": [0.0, 0.0, 0.0, 0.0], "index": 0}])),
    )
    gw = _gateway()
    with pytest.raises(EmbeddingError):
        gw.embed(["a", "b"])


def test_dimension_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx,
        "Client",
        _client_class(lambda kw: _ok_resp([{"embedding": [0.0, 0.0], "index": 0}])),
    )
    gw = _gateway()
    with pytest.raises(EmbeddingError):
        gw.embed(["a"])


def test_error_message_excludes_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda kw: _FakeResp(status_code=500)))
    gw = _gateway(api_key="secret-key-abc123")
    with pytest.raises(EmbeddingError) as exc:
        gw.embed(["a"])
    assert "secret-key-abc123" not in str(exc.value)
    assert "secret-key-abc123" not in repr(exc.value)


def test_rejects_batch_size_over_16() -> None:
    with pytest.raises(ValueError):
        _gateway(batch_size=17)


def test_rejects_non_positive_timeout() -> None:
    with pytest.raises(ValueError):
        _gateway(timeout=0)
    with pytest.raises(ValueError):
        _gateway(timeout=-1)


def test_rejects_blank_endpoint_api_key_model() -> None:
    with pytest.raises(ValueError):
        _gateway(endpoint="   ")
    with pytest.raises(ValueError):
        _gateway(api_key="   ")
    with pytest.raises(ValueError):
        _gateway(model="   ")


def test_rejects_endpoint_without_embeddings_path() -> None:
    with pytest.raises(ValueError):
        _gateway(endpoint="https://example.test/v4")


def _resp_with(items: list[dict[str, object]]) -> object:
    return _client_class(lambda kw: _ok_resp(items))


def test_index_missing_field_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx,
        "Client",
        _resp_with(
            [{"embedding": [0.0, 0.0, 0.0, 0.0]}, {"embedding": [0.0, 0.0, 0.0, 0.0], "index": 1}]
        ),
    )
    gw = _gateway()
    with pytest.raises(EmbeddingError):
        gw.embed(["a", "b"])


def test_index_duplicate_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx,
        "Client",
        _resp_with(
            [
                {"embedding": [0.0, 0.0, 0.0, 0.0], "index": 0},
                {"embedding": [0.0, 0.0, 0.0, 0.0], "index": 0},
            ]
        ),
    )
    gw = _gateway()
    with pytest.raises(EmbeddingError):
        gw.embed(["a", "b"])


def test_index_out_of_range_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx,
        "Client",
        _resp_with(
            [
                {"embedding": [0.0, 0.0, 0.0, 0.0], "index": 0},
                {"embedding": [0.0, 0.0, 0.0, 0.0], "index": 2},
            ]
        ),
    )
    gw = _gateway()
    with pytest.raises(EmbeddingError):
        gw.embed(["a", "b"])


def test_index_bool_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx,
        "Client",
        _resp_with(
            [
                {"embedding": [0.0, 0.0, 0.0, 0.0], "index": True},
                {"embedding": [0.0, 0.0, 0.0, 0.0], "index": 1},
            ]
        ),
    )
    gw = _gateway()
    with pytest.raises(EmbeddingError):
        gw.embed(["a", "b"])


def test_unordered_response_restores_order(monkeypatch: pytest.MonkeyPatch) -> None:
    vec0 = [1.0, 0.0, 0.0, 0.0]
    vec1 = [0.0, 1.0, 0.0, 0.0]
    monkeypatch.setattr(
        httpx,
        "Client",
        _resp_with([{"embedding": vec1, "index": 1}, {"embedding": vec0, "index": 0}]),
    )
    gw = _gateway()
    out = gw.embed(["a", "b"])
    assert out[0] == vec0
    assert out[1] == vec1


def test_vector_element_string_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx,
        "Client",
        _resp_with([{"embedding": ["x", 0.0, 0.0, 0.0], "index": 0}]),
    )
    gw = _gateway()
    with pytest.raises(EmbeddingError):
        gw.embed(["a"])


def test_vector_element_bool_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx,
        "Client",
        _resp_with([{"embedding": [True, 0.0, 0.0, 0.0], "index": 0}]),
    )
    gw = _gateway()
    with pytest.raises(EmbeddingError):
        gw.embed(["a"])


def test_vector_element_nan_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx,
        "Client",
        _resp_with([{"embedding": [float("nan"), 0.0, 0.0, 0.0], "index": 0}]),
    )
    gw = _gateway()
    with pytest.raises(EmbeddingError):
        gw.embed(["a"])


def test_vector_element_inf_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        httpx,
        "Client",
        _resp_with([{"embedding": [float("inf"), 0.0, 0.0, 0.0], "index": 0}]),
    )
    gw = _gateway()
    with pytest.raises(EmbeddingError):
        gw.embed(["a"])


def test_underlying_exception_cause_cleared(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(kw: dict[str, object]) -> _FakeResp:
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(httpx, "Client", _client_class(responder))
    gw = _gateway()
    with pytest.raises(EmbeddingError) as exc:
        gw.embed(["a"])
    assert exc.value.__cause__ is None


def test_json_error_cause_cleared(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "Client", _client_class(lambda kw: _FakeResp(json_error=True)))
    gw = _gateway()
    with pytest.raises(EmbeddingError) as exc:
        gw.embed(["a"])
    assert exc.value.__cause__ is None
