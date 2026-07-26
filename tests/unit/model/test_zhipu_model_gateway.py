"""Phase 4 P4-B2 ZhipuModelGateway Mock HTTP 测试。

全部使用 mock transport，不联网。
复用 B5 _client_class 模式。
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable

import httpx
import pytest
from pydantic import BaseModel, ConfigDict, field_validator

from reqpilot.domain.errors import (
    ModelAuthenticationError,
    ModelGatewayError,
    ModelProtocolError,
    ModelRateLimitError,
    ModelSchemaValidationError,
    ModelTransientError,
    ValidationError,
)
from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelMessageRole, ModelRole
from reqpilot.infrastructure.model.zhipu_model_gateway import (
    ZhipuModelGateway,
    ZhipuRoleParameters,
)

# ================================================================== #
# Helpers
# ================================================================== #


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


def _fixture_params(**overrides: object) -> ZhipuRoleParameters:
    """测试用固定参数，非生产默认值。"""
    return ZhipuRoleParameters(
        thinking_type=overrides.pop("thinking_type", "enabled"),
        reasoning_effort=overrides.pop("reasoning_effort", "high"),
        max_tokens=overrides.pop("max_tokens", 4096),
        **overrides,  # type: ignore[arg-type]
    )


def _fixture_role_parameters(
    *,
    fast: ZhipuRoleParameters | None = None,
    standard: ZhipuRoleParameters | None = None,
    reasoning: ZhipuRoleParameters | None = None,
) -> dict[ModelRole, ZhipuRoleParameters]:
    return {
        ModelRole.FAST: fast
        or ZhipuRoleParameters(thinking_type="disabled", reasoning_effort=None, max_tokens=1024),
        ModelRole.STANDARD: standard
        or ZhipuRoleParameters(thinking_type="enabled", reasoning_effort="high", max_tokens=4096),
        ModelRole.REASONING: reasoning
        or ZhipuRoleParameters(thinking_type="enabled", reasoning_effort="max", max_tokens=8192),
    }


def _gateway(**overrides: object) -> ZhipuModelGateway:
    defaults: dict[str, object] = {
        "api_key": "test-key-123",
        "endpoint": "https://api.test/v4/chat/completions",
        "model": "glm-5.2",
        "role_parameters": _fixture_role_parameters(),
        "timeout": 5.0,
        "max_retries": 0,
        "sleeper": lambda s: None,
    }
    defaults.update({k: v for k, v in overrides.items() if v is not None})
    return ZhipuModelGateway(**defaults)  # type: ignore[arg-type]


class _SchemaA(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str
    confidence: float


class _SchemaB(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    priority: int


class SchemaWithValidator(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: int

    @field_validator("value")
    @classmethod
    def _positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("must be positive")
        return v


from uuid import UUID  # noqa: E402

_TRACE_ID = UUID("11111111-1111-1111-1111-111111111111")


def _ctx(**overrides: object) -> ModelCallContext:
    defaults: dict[str, object] = {
        "trace_id": _TRACE_ID,
        "operation": "test_extraction",
    }
    defaults.update(overrides)
    return ModelCallContext(**defaults)  # type: ignore[arg-type]


def _usr(content: str) -> ModelMessage:
    return ModelMessage(role=ModelMessageRole.USER, content=content)


def _sys(content: str) -> ModelMessage:
    return ModelMessage(role=ModelMessageRole.SYSTEM, content=content)


def _ok_content(schema: type[BaseModel]) -> str:
    """返回符合 schema 的最小合法 JSON。"""
    if schema is _SchemaA:
        return '{"summary":"ok","confidence":0.9}'
    if schema is _SchemaB:
        return '{"title":"t","priority":5}'
    if schema is SchemaWithValidator:
        return '{"value":10}'
    raise ValueError(f"Unknown schema: {schema}")


def _ok_resp(schema: type[BaseModel], **usage_overrides: object) -> _FakeResp:
    usage: dict[str, object] = {
        "prompt_tokens": 100,
        "completion_tokens": 50,
        "total_tokens": 150,
    }
    usage.update(usage_overrides)  # type: ignore[arg-type]
    return _FakeResp(
        json_data={
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"content": _ok_content(schema)},
                }
            ],
            "usage": usage,
        }
    )


# ================================================================== #
# A. 构造与角色配置
# ================================================================== #


class TestConstruction:
    def test_no_network_on_construct(self) -> None:
        _gateway()

    def test_all_roles_present(self) -> None:
        _gateway(role_parameters=_fixture_role_parameters())

    def test_missing_role_rejected(self) -> None:
        rp = _fixture_role_parameters()
        del rp[ModelRole.FAST]
        with pytest.raises(ValueError, match="缺少"):
            _gateway(role_parameters=rp)

    def test_extra_key_rejected(self) -> None:
        rp = _fixture_role_parameters()
        rp["extra"] = _fixture_params()  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="额外"):
            _gateway(role_parameters=rp)  # type: ignore[arg-type]

    def test_fast_disabled_no_reasoning(self) -> None:
        params = ZhipuRoleParameters(
            thinking_type="disabled", reasoning_effort=None, max_tokens=1024
        )
        assert params.thinking_type == "disabled"
        assert params.reasoning_effort is None

    def test_standard_enabled_high(self) -> None:
        params = ZhipuRoleParameters(
            thinking_type="enabled", reasoning_effort="high", max_tokens=4096
        )
        assert params.reasoning_effort == "high"

    def test_reasoning_enabled_max(self) -> None:
        params = ZhipuRoleParameters(
            thinking_type="enabled", reasoning_effort="max", max_tokens=8192
        )
        assert params.reasoning_effort == "max"

    def test_disabled_with_effort_rejected(self) -> None:
        with pytest.raises(ValueError, match="reasoning_effort 必须为 None"):
            ZhipuRoleParameters(thinking_type="disabled", reasoning_effort="high", max_tokens=4096)

    def test_enabled_without_effort_rejected(self) -> None:
        with pytest.raises(ValueError, match="reasoning_effort 不能为 None"):
            ZhipuRoleParameters(thinking_type="enabled", reasoning_effort=None, max_tokens=4096)

    def test_illegal_alias_low_rejected(self) -> None:
        with pytest.raises(ValueError, match="high/max"):
            ZhipuRoleParameters(
                thinking_type="enabled",
                reasoning_effort="low",
                max_tokens=4096,  # type: ignore[arg-type]
            )

    def test_illegal_alias_xhigh_rejected(self) -> None:
        with pytest.raises(ValueError, match="high/max"):
            ZhipuRoleParameters(
                thinking_type="enabled",
                reasoning_effort="xhigh",
                max_tokens=4096,  # type: ignore[arg-type]
            )

    def test_max_tokens_min(self) -> None:
        p = ZhipuRoleParameters(thinking_type="disabled", reasoning_effort=None, max_tokens=1)
        assert p.max_tokens == 1

    def test_max_tokens_max(self) -> None:
        p = ZhipuRoleParameters(thinking_type="disabled", reasoning_effort=None, max_tokens=131072)
        assert p.max_tokens == 131072

    def test_max_tokens_zero_rejected(self) -> None:
        with pytest.raises(ValueError, match="1..131072"):
            ZhipuRoleParameters(thinking_type="disabled", reasoning_effort=None, max_tokens=0)

    def test_max_tokens_too_large_rejected(self) -> None:
        with pytest.raises(ValueError, match="1..131072"):
            ZhipuRoleParameters(thinking_type="disabled", reasoning_effort=None, max_tokens=131073)

    def test_max_tokens_bool_rejected(self) -> None:
        with pytest.raises(ValueError, match="bool"):
            ZhipuRoleParameters(
                thinking_type="disabled",
                reasoning_effort=None,
                max_tokens=True,  # type: ignore[arg-type]
            )

    def test_invalid_thinking_type_rejected(self) -> None:
        with pytest.raises(ValueError, match="enabled/disabled"):
            ZhipuRoleParameters(
                thinking_type="auto",
                reasoning_effort=None,
                max_tokens=1024,  # type: ignore[arg-type]
            )

    def test_api_key_blank_rejected(self) -> None:
        with pytest.raises(ValueError, match="api_key"):
            _gateway(api_key="   ")

    def test_endpoint_not_url_rejected(self) -> None:
        with pytest.raises(ValueError, match="endpoint"):
            _gateway(endpoint="not-a-url")

    def test_model_blank_rejected(self) -> None:
        with pytest.raises(ValueError, match="model"):
            _gateway(model="")

    def test_max_retries_bool_rejected(self) -> None:
        with pytest.raises(ValueError, match="max_retries"):
            _gateway(max_retries=True)  # type: ignore[arg-type]

    def test_repr_omits_api_key(self) -> None:
        gw = _gateway(api_key="secret-abc-123")
        r = repr(gw)
        assert "secret-abc-123" not in r


# ================================================================== #
# B. Request Body
# ================================================================== #


class TestRequestBody:
    def test_endpoint_correct(self, monkeypatch: pytest.MonkeyPatch) -> None:
        urls: list[str] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            urls.append(url)
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway(endpoint="https://my.api/v4/chat").generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert urls[0] == "https://my.api/v4/chat"

    def test_model_in_body(self, monkeypatch: pytest.MonkeyPatch) -> None:
        bodies: list[dict] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            bodies.append(kw["json"])
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway(model="glm-5.2").generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert bodies[0]["model"] == "glm-5.2"

    def test_response_format_json_object(self, monkeypatch: pytest.MonkeyPatch) -> None:
        bodies: list[dict] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            bodies.append(kw["json"])
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert bodies[0]["response_format"] == {"type": "json_object"}

    def test_stream_false(self, monkeypatch: pytest.MonkeyPatch) -> None:
        bodies: list[dict] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            bodies.append(kw["json"])
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert bodies[0]["stream"] is False

    def test_do_sample_false(self, monkeypatch: pytest.MonkeyPatch) -> None:
        bodies: list[dict] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            bodies.append(kw["json"])
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert bodies[0]["do_sample"] is False

    def test_no_temperature(self, monkeypatch: pytest.MonkeyPatch) -> None:
        bodies: list[dict] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            bodies.append(kw["json"])
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert "temperature" not in bodies[0]
        assert "top_p" not in bodies[0]

    def test_fast_no_reasoning_effort(self, monkeypatch: pytest.MonkeyPatch) -> None:
        bodies: list[dict] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            bodies.append(kw["json"])
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway().generate_structured(
            role=ModelRole.FAST,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert "reasoning_effort" not in bodies[0]

    def test_standard_reasoning_effort_high(self, monkeypatch: pytest.MonkeyPatch) -> None:
        bodies: list[dict] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            bodies.append(kw["json"])
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert bodies[0]["reasoning_effort"] == "high"

    def test_reasoning_reasoning_effort_max(self, monkeypatch: pytest.MonkeyPatch) -> None:
        bodies: list[dict] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            bodies.append(kw["json"])
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway().generate_structured(
            role=ModelRole.REASONING,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert bodies[0]["reasoning_effort"] == "max"

    def test_max_tokens_from_role(self, monkeypatch: pytest.MonkeyPatch) -> None:
        bodies: list[dict] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            bodies.append(kw["json"])
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway().generate_structured(
            role=ModelRole.FAST,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert bodies[0]["max_tokens"] == 1024

    def test_context_not_in_body(self, monkeypatch: pytest.MonkeyPatch) -> None:
        bodies: list[dict] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            bodies.append(kw["json"])
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(operation="secret_op"),
        )
        body_str = json.dumps(bodies[0])
        assert "secret_op" not in body_str

    def test_no_context_in_body(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """ModelCallContext 字段不得发送给供应商。"""
        bodies: list[dict] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            bodies.append(kw["json"])
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(operation="secret_op", prompt_version="p1"),
        )
        body_str = json.dumps(bodies[0])
        assert "secret_op" not in body_str
        assert str(_TRACE_ID) not in body_str
        assert "prompt_version" not in body_str
        assert "project_id" not in body_str
        assert "trace_id" not in body_str
        assert "operation" not in body_str


# ================================================================== #
# C. Messages / Schema
# ================================================================== #


class TestMessages:
    def test_empty_messages_rejected(self) -> None:
        with pytest.raises(ValidationError, match="不能为空"):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[],
                output_schema=_SchemaA,
                context=_ctx(),
            )

    def test_no_user_rejected(self) -> None:
        with pytest.raises(ValidationError, match="USER"):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_sys("system only")],
                output_schema=_SchemaA,
                context=_ctx(),
            )

    def test_non_model_message_rejected(self) -> None:
        with pytest.raises(ValidationError, match="ModelMessage"):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[{"role": "user", "content": "test"}],  # type: ignore[arg-type]
                output_schema=_SchemaA,
                context=_ctx(),
            )

    def test_provider_messages_order(self, monkeypatch: pytest.MonkeyPatch) -> None:
        bodies: list[dict] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            bodies.append(kw["json"])
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("question")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        msgs = bodies[0]["messages"]
        # 第一条是注入的 schema system message
        assert msgs[0]["role"] == "system"
        assert isinstance(msgs[0]["content"], str)
        assert "Schema" in msgs[0]["content"]
        # 第二条是调用方的 user
        assert msgs[1]["role"] == "user"
        assert msgs[1]["content"] == "question"

    def test_schema_instruction_parseable(self, monkeypatch: pytest.MonkeyPatch) -> None:
        bodies: list[dict] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            bodies.append(kw["json"])
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        content = bodies[0]["messages"][0]["content"]
        # 提取 schema JSON 部分（位于 "Schema:\n" 之后的第一个 JSON object）
        schema_start = content.index("Schema:\n") + len("Schema:\n")
        # 找到 JSON object 结束位置——匹配闭合大括号
        depth = 0
        schema_end = schema_start
        for i in range(schema_start, len(content)):
            if content[i] == "{":
                depth += 1
            elif content[i] == "}":
                depth -= 1
                if depth == 0:
                    schema_end = i + 1
                    break
        schema_str = content[schema_start:schema_end]
        parsed = json.loads(schema_str)
        expected = _SchemaA.model_json_schema()
        assert parsed == expected

    def test_input_messages_not_modified(self, monkeypatch: pytest.MonkeyPatch) -> None:
        msgs = [_usr("original")]
        original_first = msgs[0]

        def responder(url: str, kw: dict) -> _FakeResp:
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=msgs,
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert msgs[0] is original_first
        assert msgs[0].content == "original"

    def test_system_user_assistant_mapping(self, monkeypatch: pytest.MonkeyPatch) -> None:
        bodies: list[dict] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            bodies.append(kw["json"])
            return _ok_resp(_SchemaA)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=[
                _sys("instructions"),
                _usr("query"),
                ModelMessage(role=ModelMessageRole.ASSISTANT, content="previous"),
            ],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        provider_msgs = bodies[0]["messages"]
        roles = [m["role"] for m in provider_msgs[1:]]  # skip injected first
        assert roles == ["system", "user", "assistant"]


# ================================================================== #
# D. Success
# ================================================================== #


class TestSuccess:
    def test_returns_correct_pydantic_type(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _ok_resp(_SchemaA)))
        result = _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert isinstance(result, _SchemaA)
        assert result.summary == "ok"
        assert result.confidence == 0.9

    def test_same_adapter_two_schemas(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls = [0]

        def responder(url: str, kw: dict) -> _FakeResp:
            calls[0] += 1
            if calls[0] == 1:
                return _ok_resp(_SchemaA)
            return _ok_resp(_SchemaB)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        gw = _gateway()
        r1 = gw.generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert isinstance(r1, _SchemaA)
        r2 = gw.generate_structured(
            role=ModelRole.FAST,
            messages=[_usr("test")],
            output_schema=_SchemaB,
            context=_ctx(),
        )
        assert isinstance(r2, _SchemaB)

    def test_extra_forbid_respected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {
                                "content": '{"summary":"ok","confidence":0.5,"extra":"bad"}'
                            },
                        }
                    ],
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelSchemaValidationError, match="_SchemaA"):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )

    def test_business_validator_executed(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": '{"value":-5}'},
                        }
                    ],
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelSchemaValidationError, match="SchemaWithValidator"):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=SchemaWithValidator,
                context=_ctx(),
            )

    def test_usage_parsed(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _ok_resp(_SchemaA)))
        result = _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert isinstance(result, _SchemaA)

    def test_usage_missing_still_ok(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": _ok_content(_SchemaA)},
                        }
                    ],
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        result = _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert result.summary == "ok"


# ================================================================== #
# E. Protocol / Schema Failure
# ================================================================== #


class TestProtocolFailures:
    def _run(self, json_data: dict, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(json_data=json_data)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelProtocolError):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )

    def test_top_level_not_object(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run({"choices": "not-list"}, monkeypatch)  # type: ignore[dict-item]

    def test_choices_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run({}, monkeypatch)

    def test_choices_not_list(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run({"choices": "not-list"}, monkeypatch)  # type: ignore[dict-item]

    def test_choices_empty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run({"choices": []}, monkeypatch)

    def test_choices_multiple(self, monkeypatch: pytest.MonkeyPatch) -> None:
        data = {
            "choices": [
                {"finish_reason": "stop", "message": {"content": '{"a":1}'}},
                {"finish_reason": "stop", "message": {"content": '{"a":2}'}},
            ]
        }
        self._run(data, monkeypatch)  # type: ignore[arg-type]

    def test_message_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run({"choices": [{"finish_reason": "stop"}]}, monkeypatch)

    def test_message_not_object(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run(
            {"choices": [{"finish_reason": "stop", "message": "str"}]},
            monkeypatch,  # type: ignore[dict-item]
        )

    def test_content_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run({"choices": [{"finish_reason": "stop", "message": {}}]}, monkeypatch)

    def test_content_not_str(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run(
            {"choices": [{"finish_reason": "stop", "message": {"content": 123}}]},  # type: ignore[dict-item]
            monkeypatch,
        )

    def test_content_blank(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run(
            {"choices": [{"finish_reason": "stop", "message": {"content": "   "}}]},
            monkeypatch,
        )

    def test_content_not_json(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run(
            {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": "not json"},
                    }
                ]
            },
            monkeypatch,
        )

    def test_content_json_not_object(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run(
            {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": "[1,2,3]"},
                    }
                ]
            },
            monkeypatch,
        )

    def test_finish_reason_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run(
            {"choices": [{"message": {"content": '{"a":1}'}}]},
            monkeypatch,
        )

    def test_finish_reason_length(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "length",
                            "message": {"content": '{"summary":"ok","confidence":0.5}'},
                        }
                    ],
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelProtocolError, match="length"):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )

    def test_other_non_stop_finish_reason(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "sensitive",
                            "message": {"content": '{"summary":"ok","confidence":0.5}'},
                        }
                    ],
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelProtocolError, match="sensitive"):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )


class TestSchemaFailures:
    def test_missing_field(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": '{"summary":"ok"}'},
                        }
                    ],
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelSchemaValidationError, match="_SchemaA"):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )

    def test_extra_field(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {
                                "content": '{"summary":"ok","confidence":0.5,"extra":"bad"}'
                            },
                        }
                    ],
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelSchemaValidationError):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )

    def test_field_type_wrong(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": '{"summary":123,"confidence":0.5}'},
                        }
                    ],
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelSchemaValidationError):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )

    def test_schema_error_does_not_leak_content(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {
                                "content": (
                                    '{"summary":"secret content here",'
                                    '"confidence":0.5,"extra":"leaked"}'
                                )
                            },
                        }
                    ],
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelSchemaValidationError) as exc:
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )
        msg = str(exc.value)
        assert "secret content here" not in msg
        assert "leaked" not in msg

    def test_usage_type_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": _ok_content(_SchemaA)},
                        }
                    ],
                    "usage": "not-object",
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelProtocolError):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )

    def test_usage_bool_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": _ok_content(_SchemaA)},
                        }
                    ],
                    "usage": {
                        "prompt_tokens": True,
                        "completion_tokens": 50,
                        "total_tokens": 150,
                    },
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelProtocolError, match="bool"):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )

    def test_usage_negative_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": _ok_content(_SchemaA)},
                        }
                    ],
                    "usage": {
                        "prompt_tokens": -1,
                        "completion_tokens": 50,
                        "total_tokens": 150,
                    },
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelProtocolError, match="负数"):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )

    def test_usage_extra_fields_allowed(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """供应商返回额外 usage 字段（如 details）时允许通过。"""

        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": _ok_content(_SchemaA)},
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 100,
                        "completion_tokens": 50,
                        "total_tokens": 150,
                        "completion_tokens_details": {"accepted": 40},
                    },
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        result = _gateway().generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert result.summary == "ok"

    def test_usage_missing_standard_key_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": _ok_content(_SchemaA)},
                        }
                    ],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 50},
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelProtocolError, match="缺少"):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )

    def test_usage_total_inconsistent(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": _ok_content(_SchemaA)},
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 100,
                        "completion_tokens": 50,
                        "total_tokens": 999,
                    },
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelProtocolError, match="不等于"):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )


# ================================================================== #
# F. HTTP / Retry
# ================================================================== #


class TestRetry:
    def test_400_no_retry(self, monkeypatch: pytest.MonkeyPatch) -> None:
        count = [0]

        def responder(url: str, kw: dict) -> _FakeResp:
            count[0] += 1
            return _FakeResp(status_code=400)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelGatewayError):
            _gateway(max_retries=2).generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )
        assert count[0] == 1

    def test_401_no_retry(self, monkeypatch: pytest.MonkeyPatch) -> None:
        count = [0]

        def responder(url: str, kw: dict) -> _FakeResp:
            count[0] += 1
            return _FakeResp(status_code=401)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelAuthenticationError):
            _gateway(max_retries=2).generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )
        assert count[0] == 1

    def test_403_no_retry(self, monkeypatch: pytest.MonkeyPatch) -> None:
        count = [0]

        def responder(url: str, kw: dict) -> _FakeResp:
            count[0] += 1
            return _FakeResp(status_code=403)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelAuthenticationError):
            _gateway(max_retries=2).generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )
        assert count[0] == 1

    def test_429_exact_retry(self, monkeypatch: pytest.MonkeyPatch) -> None:
        count = [0]

        def responder(url: str, kw: dict) -> _FakeResp:
            count[0] += 1
            return _FakeResp(status_code=429)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelRateLimitError):
            _gateway(max_retries=2).generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )
        assert count[0] == 3  # 1 + 2 retries = 3 total

    def test_500_exact_retry(self, monkeypatch: pytest.MonkeyPatch) -> None:
        count = [0]

        def responder(url: str, kw: dict) -> _FakeResp:
            count[0] += 1
            return _FakeResp(status_code=500)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelTransientError):
            _gateway(max_retries=2).generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )
        assert count[0] == 3

    def test_timeout_exact_retry(self, monkeypatch: pytest.MonkeyPatch) -> None:
        count = [0]

        def responder(url: str, kw: dict) -> _FakeResp:
            count[0] += 1
            raise httpx.ReadTimeout("timeout")

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelTransientError):
            _gateway(max_retries=1).generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )
        assert count[0] == 2

    def test_schema_error_no_retry(self, monkeypatch: pytest.MonkeyPatch) -> None:
        count = [0]

        def responder(url: str, kw: dict) -> _FakeResp:
            count[0] += 1
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": '{"bad":"json"}'},
                        }
                    ],
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelSchemaValidationError):
            _gateway(max_retries=2).generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )
        assert count[0] == 1

    def test_protocol_error_no_retry(self, monkeypatch: pytest.MonkeyPatch) -> None:
        count = [0]

        def responder(url: str, kw: dict) -> _FakeResp:
            count[0] += 1
            return _FakeResp(json_data={"choices": []})

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelProtocolError):
            _gateway(max_retries=2).generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )
        assert count[0] == 1

    def test_sleeper_receives_exact_calls(self, monkeypatch: pytest.MonkeyPatch) -> None:
        slept: list[float] = []

        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(status_code=500)

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        with pytest.raises(ModelTransientError):
            _gateway(max_retries=2, sleeper=lambda s: slept.append(s)).generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )
        assert len(slept) == 2  # 2 retries, 3 attempts total


# ================================================================== #
# G. Logging
# ================================================================== #


class TestLogging:
    def _log_gateway(self, logger: logging.Logger) -> ZhipuModelGateway:
        return _gateway(  # type: ignore[call-arg]
            role_parameters=_fixture_role_parameters(),
            logger=logger,
        )

    def test_success_event_fields(self, monkeypatch: pytest.MonkeyPatch) -> None:
        records: list[logging.LogRecord] = []
        buf = logging.getLogger("test_success")
        buf.setLevel(logging.INFO)

        class _Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                records.append(record)

        buf.addHandler(_Capture())

        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _ok_resp(_SchemaA)))
        gw = _gateway(logger=buf)
        gw.generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(operation="test_op"),
        )
        assert len(records) == 1
        extra = records[0].__dict__
        assert extra["trace_id"] == str(_TRACE_ID)
        assert extra["model_role"] == "standard"
        assert extra["provider"] == "zhipu"
        assert extra["model"] == "glm-5.2"
        assert extra["prompt_tokens"] == 100
        assert extra["completion_tokens"] == 50
        assert extra["total_tokens"] == 150
        assert extra["event"] == "model_call_succeeded"
        assert extra["status"] == "succeeded"
        assert extra["error_type"] is None
        assert extra["operation"] == "test_op"

    def test_failure_event_fields(self, monkeypatch: pytest.MonkeyPatch) -> None:
        records: list[logging.LogRecord] = []
        buf = logging.getLogger("test_failure")
        buf.setLevel(logging.WARNING)

        class _Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                records.append(record)

        buf.addHandler(_Capture())

        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(status_code=500)))
        gw = _gateway(logger=buf)
        with pytest.raises(ModelTransientError):
            gw.generate_structured(
                role=ModelRole.FAST,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(operation="failing_op"),
            )
        assert len(records) == 1
        extra = records[0].__dict__
        assert extra["event"] == "model_call_failed"
        assert extra["status"] == "failed"
        assert extra["error_type"] == "ModelTransientError"

    def test_latency_predictable(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _ok_resp(_SchemaA)))
        times = [0.0, 0.123]
        clock = iter(times).__next__
        gw = _gateway(clock=clock)
        result = gw.generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        assert isinstance(result, _SchemaA)

    def test_latency_includes_validation(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """latency 必须在 schema validation 完成后计算。"""
        records: list[logging.LogRecord] = []
        buf = logging.getLogger("test_latency")
        buf.setLevel(logging.INFO)

        class _Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                records.append(record)

        buf.addHandler(_Capture())
        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _ok_resp(_SchemaA)))
        times = [100.0, 100.55]  # 550ms
        clock = iter(times).__next__
        gw = _gateway(clock=clock, logger=buf)
        gw.generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        extra = records[0].__dict__
        assert extra["latency_ms"] == pytest.approx(550.0, abs=1.0)

    def test_latency_on_protocol_failure(self, monkeypatch: pytest.MonkeyPatch) -> None:
        records: list[logging.LogRecord] = []
        buf = logging.getLogger("test_latency_fail")
        buf.setLevel(logging.WARNING)

        class _Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                records.append(record)

        buf.addHandler(_Capture())
        empty_resp = _FakeResp(json_data={"choices": []})
        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: empty_resp))
        times = [0.0, 0.42]
        clock = iter(times).__next__
        gw = _gateway(clock=clock, logger=buf)
        with pytest.raises(ModelProtocolError):
            gw.generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )
        extra = records[0].__dict__
        assert extra["latency_ms"] == pytest.approx(420.0, abs=1.0)

    def test_latency_on_transient_failure(self, monkeypatch: pytest.MonkeyPatch) -> None:
        records: list[logging.LogRecord] = []
        buf = logging.getLogger("test_latency_trans")
        buf.setLevel(logging.WARNING)

        class _Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                records.append(record)

        buf.addHandler(_Capture())
        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(status_code=500)))
        times = [0.0, 0.25]
        clock = iter(times).__next__
        gw = _gateway(clock=clock, max_retries=0, logger=buf)
        with pytest.raises(ModelTransientError):
            gw.generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )
        extra = records[0].__dict__
        assert extra["latency_ms"] == pytest.approx(250.0, abs=1.0)

    def test_usage_in_log(self, monkeypatch: pytest.MonkeyPatch) -> None:
        records: list[logging.LogRecord] = []
        buf = logging.getLogger("test_usage_log")
        buf.setLevel(logging.INFO)

        class _Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                records.append(record)

        buf.addHandler(_Capture())
        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _ok_resp(_SchemaA)))
        gw = _gateway(logger=buf)
        gw.generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        extra = records[0].__dict__
        assert extra["prompt_tokens"] == 100

    def test_usage_missing_logs_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        records: list[logging.LogRecord] = []
        buf = logging.getLogger("test_usage_none")
        buf.setLevel(logging.INFO)

        class _Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                records.append(record)

        buf.addHandler(_Capture())

        def responder(url: str, kw: dict) -> _FakeResp:
            return _FakeResp(
                json_data={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": _ok_content(_SchemaA)},
                        }
                    ],
                }
            )

        monkeypatch.setattr(httpx, "Client", _client_class(responder))
        gw = _gateway(logger=buf)
        gw.generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        extra = records[0].__dict__
        assert extra["prompt_tokens"] is None

    def test_log_no_api_key(self, monkeypatch: pytest.MonkeyPatch) -> None:
        records: list[logging.LogRecord] = []
        buf = logging.getLogger("test_no_key")
        buf.setLevel(logging.INFO)

        class _Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                records.append(record)

        buf.addHandler(_Capture())
        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _ok_resp(_SchemaA)))
        gw = _gateway(api_key="secret-key-xyz", logger=buf)
        gw.generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        msg = str(records[0])
        assert "secret-key-xyz" not in msg

    def test_log_no_user_content(self, monkeypatch: pytest.MonkeyPatch) -> None:
        records: list[logging.LogRecord] = []
        buf = logging.getLogger("test_no_content")
        buf.setLevel(logging.INFO)

        class _Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                records.append(record)

        buf.addHandler(_Capture())
        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _ok_resp(_SchemaA)))
        gw = _gateway(logger=buf)
        gw.generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("my secret question")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        msg = str(records[0])
        assert "my secret question" not in msg

    def test_log_no_raw_model_content(self, monkeypatch: pytest.MonkeyPatch) -> None:
        records: list[logging.LogRecord] = []
        buf = logging.getLogger("test_no_raw")
        buf.setLevel(logging.INFO)

        class _Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                records.append(record)

        buf.addHandler(_Capture())
        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _ok_resp(_SchemaA)))
        gw = _gateway(logger=buf)
        gw.generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        msg = str(records[0])
        assert "summary" not in msg

    def test_log_no_schema(self, monkeypatch: pytest.MonkeyPatch) -> None:
        records: list[logging.LogRecord] = []
        buf = logging.getLogger("test_no_schema")
        buf.setLevel(logging.INFO)

        class _Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                records.append(record)

        buf.addHandler(_Capture())
        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _ok_resp(_SchemaA)))
        gw = _gateway(logger=buf)
        gw.generate_structured(
            role=ModelRole.STANDARD,
            messages=[_usr("test")],
            output_schema=_SchemaA,
            context=_ctx(),
        )
        msg = str(records[0])
        assert '"summary"' not in msg
        assert '"confidence"' not in msg

    def test_log_no_exception_text(self, monkeypatch: pytest.MonkeyPatch) -> None:
        records: list[logging.LogRecord] = []
        buf = logging.getLogger("test_no_exc")
        buf.setLevel(logging.WARNING)

        class _Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                records.append(record)

        buf.addHandler(_Capture())
        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(status_code=500)))
        gw = _gateway(logger=buf)
        with pytest.raises(ModelTransientError):
            gw.generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )
        msg = str(records[0])
        assert "ModelTransientError" not in msg


# ================================================================== #
# 额外：输入校验错误类型
# ================================================================== #


class TestInputValidation:
    def test_role_not_enum(self) -> None:
        with pytest.raises(ValidationError):
            _gateway().generate_structured(
                role="fast",  # type: ignore[arg-type]
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )

    def test_context_wrong_type(self) -> None:
        with pytest.raises(ValidationError):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context={"trace_id": _TRACE_ID},  # type: ignore[arg-type]
            )

    def test_output_schema_not_basemodel(self) -> None:
        with pytest.raises(ValidationError):
            _gateway().generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=str,  # type: ignore[arg-type]
                context=_ctx(),
            )

    def test_api_key_not_leaked_in_exception(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(httpx, "Client", _client_class(lambda u, k: _FakeResp(status_code=500)))
        with pytest.raises(ModelTransientError) as exc:
            _gateway(api_key="secret-abc-123").generate_structured(
                role=ModelRole.STANDARD,
                messages=[_usr("test")],
                output_schema=_SchemaA,
                context=_ctx(),
            )
        assert "secret-abc-123" not in str(exc.value)
        assert "secret-abc-123" not in repr(exc.value)
