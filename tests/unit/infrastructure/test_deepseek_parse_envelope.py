"""DeepSeek _parse_envelope 单元测试——覆盖空 content 场景。"""

from __future__ import annotations

import pytest

from reqpilot.domain.errors import (
    ModelEmptyResponseError,
    ModelOutputTruncatedError,
    ModelProtocolError,
)
from reqpilot.infrastructure.model.deepseek_model_gateway import (
    _parse_envelope,
)

# ── helpers ──


def _ok_body(
    *,
    content: object = '{"key":"value"}',
    finish_reason: str = "stop",
    prompt_tokens: int = 10,
    completion_tokens: int = 5,
    total_tokens: int = 15,
    reasoning_content: str | None = None,
) -> dict[str, object]:
    msg: dict[str, object] = {"role": "assistant", "content": content}
    if reasoning_content is not None:
        msg["reasoning_content"] = reasoning_content
    choice: dict[str, object] = {
        "finish_reason": finish_reason,
        "message": msg,
    }
    usage: dict[str, object] = {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
    }
    return {"choices": [choice], "usage": usage}


# ── normal cases ──


def test_content_is_valid_json_string() -> None:
    """content 为正常 JSON string 时成功解析。"""
    raw = _ok_body(content='{"answer":"ok"}')
    content, fr, pt, ct, tt = _parse_envelope(raw)
    assert content == '{"answer":"ok"}'
    assert fr == "stop"
    assert pt == 10
    assert ct == 5
    assert tt == 15


def test_finish_reason_length_does_not_block() -> None:
    """finish_reason=length 不会在 _parse_envelope 中抛异常。"""
    raw = _ok_body(content="x", finish_reason="length")
    content, fr, _, _, _ = _parse_envelope(raw)
    assert fr == "length"


# ── empty content scenarios ──


def test_content_is_none_raises_empty_response() -> None:
    """content=None 抛出 ModelEmptyResponseError。"""
    raw = _ok_body(content=None)
    with pytest.raises(ModelEmptyResponseError, match="空 content"):
        _parse_envelope(raw)


def test_content_is_empty_string_raises_empty_response() -> None:
    """content='' 抛出 ModelEmptyResponseError。"""
    raw = _ok_body(content="")
    with pytest.raises(ModelEmptyResponseError, match="空 content"):
        _parse_envelope(raw)


def test_content_is_whitespace_raises_empty_response() -> None:
    """content 为空白字符串时抛出 ModelEmptyResponseError。"""
    raw = _ok_body(content="   ")
    with pytest.raises(ModelEmptyResponseError, match="空 content"):
        _parse_envelope(raw)


def test_reasoning_content_present_content_empty_raises_empty_response() -> None:
    """reasoning_content 有值但 content 为空时，仍抛出 ModelEmptyResponseError。"""
    raw = _ok_body(
        content="",
        reasoning_content="The user wants password reset...",
    )
    with pytest.raises(ModelEmptyResponseError, match="空 content"):
        _parse_envelope(raw)


def test_empty_content_message_includes_finish_reason() -> None:
    """错误消息包含 finish_reason。"""
    raw = _ok_body(content=None, finish_reason="stop")
    with pytest.raises(ModelEmptyResponseError, match="finish_reason=stop"):
        _parse_envelope(raw)


# ── error type hierarchy ──


def test_empty_response_is_protocol_error() -> None:
    """ModelEmptyResponseError 是 ModelProtocolError 的子类。"""
    assert issubclass(ModelEmptyResponseError, ModelProtocolError)


def test_empty_response_is_gateway_error() -> None:
    """ModelEmptyResponseError 是 ModelGatewayError 的子类。"""
    from reqpilot.domain.errors import ModelGatewayError

    assert issubclass(ModelEmptyResponseError, ModelGatewayError)


# ── retry-related scenarios ──


def test_length_then_retry_no_empty_content() -> None:
    """第一次 finish_reason=length（有内容），表示截断，不是空 content。
    此测试验证 _parse_envelope 不会把 length 当空 content。"""
    raw = _ok_body(content="truncated json", finish_reason="length")
    content, fr, _, _, _ = _parse_envelope(raw)
    assert content == "truncated json"
    assert fr == "length"


def test_second_attempt_stop_but_content_empty_raises_empty_response() -> None:
    """第二次尝试 finish_reason=stop 但 content 为空时，抛出 ModelEmptyResponseError。"""
    raw = _ok_body(content="", finish_reason="stop")
    with pytest.raises(ModelEmptyResponseError, match="空 content"):
        _parse_envelope(raw)


# ── structural errors (pre-existing behavior) ──


def test_choices_missing_raises_protocol_error() -> None:
    """choices 缺失时抛出 ModelProtocolError。"""
    with pytest.raises(ModelProtocolError, match="choices"):
        _parse_envelope({})


def test_choices_not_list_raises_protocol_error() -> None:
    """choices 非 list 时抛出 ModelProtocolError。"""
    with pytest.raises(ModelProtocolError, match="choices"):
        _parse_envelope({"choices": "not_a_list"})


def test_choices_wrong_length_raises_protocol_error() -> None:
    """choices 长度不为 1 时抛出 ModelProtocolError。"""
    raw: dict[str, object] = {"choices": []}
    with pytest.raises(ModelProtocolError, match="长度"):
        _parse_envelope(raw)


def test_message_missing_raises_protocol_error() -> None:
    """message 缺失时抛出 ModelProtocolError。"""
    choice: dict[str, object] = {"finish_reason": "stop"}
    raw: dict[str, object] = {"choices": [choice]}
    with pytest.raises(ModelProtocolError, match="message"):
        _parse_envelope(raw)


def test_message_not_dict_raises_protocol_error() -> None:
    """message 非 dict 时抛出 ModelProtocolError。"""
    choice: dict[str, object] = {
        "finish_reason": "stop",
        "message": "not_a_dict",
    }
    raw: dict[str, object] = {"choices": [choice]}
    with pytest.raises(ModelProtocolError, match="message"):
        _parse_envelope(raw)
