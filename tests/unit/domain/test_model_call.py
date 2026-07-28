"""ModelCall 领域实体测试。"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from reqpilot.domain.enums import ModelCallStatus
from reqpilot.domain.model_calls.entity import ModelCall
from reqpilot.domain.modeling import ModelRole


class TestModelCallConstruction:
    def test_minimal_succeeded(self) -> None:
        mc = ModelCall(
            provider="zhipu",
            model="glm-5.2",
            model_role=ModelRole.STANDARD,
            prompt_version="requirement_extraction_v1",
            operation="requirement_extraction",
            status=ModelCallStatus.SUCCEEDED,
            schema_valid=True,
            latency_ms=1234,
            prompt_tokens=500,
            completion_tokens=200,
            total_tokens=700,
        )
        assert mc.status is ModelCallStatus.SUCCEEDED
        assert mc.schema_valid is True
        assert mc.error_type is None
        assert mc.latency_ms == 1234
        assert isinstance(mc.id, UUID)

    def test_minimal_failed(self) -> None:
        mc = ModelCall(
            provider="zhipu",
            model="glm-5.2",
            model_role=ModelRole.STANDARD,
            prompt_version="v1",
            operation="requirement_extraction",
            status=ModelCallStatus.FAILED,
            schema_valid=False,
            latency_ms=500,
            error_type="model_protocol_error",
        )
        assert mc.status is ModelCallStatus.FAILED
        assert mc.schema_valid is False
        assert mc.error_type == "model_protocol_error"

    def test_with_optional_ids(self) -> None:
        mc = ModelCall(
            provider="zhipu",
            model="glm-5.2",
            model_role=ModelRole.REASONING,
            prompt_version="v1",
            operation="issue_detection",
            status=ModelCallStatus.SUCCEEDED,
            schema_valid=True,
            latency_ms=800,
            project_id=uuid4(),
            review_run_id=uuid4(),
            workflow_execution_id=uuid4(),
        )
        assert isinstance(mc.project_id, UUID)
        assert isinstance(mc.review_run_id, UUID)

    def test_succeeded_with_error_type_raises(self) -> None:
        with pytest.raises(ValueError, match="SUCCEEDED 状态 error_type 必须为 None"):
            ModelCall(
                provider="zhipu",
                model="glm-5.2",
                model_role=ModelRole.STANDARD,
                prompt_version="v1",
                operation="op",
                status=ModelCallStatus.SUCCEEDED,
                schema_valid=True,
                latency_ms=100,
                error_type="some_error",
            )

    def test_failed_without_error_type_raises(self) -> None:
        with pytest.raises(ValueError, match="FAILED 状态 error_type 必须为非空安全代码"):
            ModelCall(
                provider="zhipu",
                model="glm-5.2",
                model_role=ModelRole.STANDARD,
                prompt_version="v1",
                operation="op",
                status=ModelCallStatus.FAILED,
                schema_valid=False,
                latency_ms=100,
            )

    def test_failed_with_blank_error_type_raises(self) -> None:
        with pytest.raises(ValueError, match="FAILED 状态 error_type 必须为非空安全代码"):
            ModelCall(
                provider="zhipu",
                model="glm-5.2",
                model_role=ModelRole.STANDARD,
                prompt_version="v1",
                operation="op",
                status=ModelCallStatus.FAILED,
                schema_valid=False,
                latency_ms=100,
                error_type="   ",
            )

    def test_negative_latency_raises(self) -> None:
        with pytest.raises(ValueError, match="latency_ms 必须 >= 0"):
            ModelCall(
                provider="zhipu",
                model="glm-5.2",
                model_role=ModelRole.STANDARD,
                prompt_version="v1",
                operation="op",
                status=ModelCallStatus.SUCCEEDED,
                schema_valid=True,
                latency_ms=-1,
            )

    def test_latency_bool_raises(self) -> None:
        with pytest.raises(ValueError, match="latency_ms 不允许 bool"):
            ModelCall(
                provider="zhipu",
                model="glm-5.2",
                model_role=ModelRole.STANDARD,
                prompt_version="v1",
                operation="op",
                status=ModelCallStatus.SUCCEEDED,
                schema_valid=True,
                latency_ms=True,  # type: ignore[arg-type]
            )

    def test_negative_tokens_raises(self) -> None:
        with pytest.raises(ValueError, match="prompt_tokens 必须 >= 0"):
            ModelCall(
                provider="zhipu",
                model="glm-5.2",
                model_role=ModelRole.STANDARD,
                prompt_version="v1",
                operation="op",
                status=ModelCallStatus.SUCCEEDED,
                schema_valid=True,
                latency_ms=100,
                prompt_tokens=-1,
            )

    def test_token_bool_raises(self) -> None:
        with pytest.raises(ValueError, match="prompt_tokens 不允许 bool"):
            ModelCall(
                provider="zhipu",
                model="glm-5.2",
                model_role=ModelRole.STANDARD,
                prompt_version="v1",
                operation="op",
                status=ModelCallStatus.SUCCEEDED,
                schema_valid=True,
                latency_ms=100,
                prompt_tokens=True,  # type: ignore[arg-type]
            )

    def test_none_tokens_ok(self) -> None:
        mc = ModelCall(
            provider="zhipu",
            model="glm-5.2",
            model_role=ModelRole.FAST,
            prompt_version="v1",
            operation="op",
            status=ModelCallStatus.SUCCEEDED,
            schema_valid=True,
            latency_ms=100,
        )
        assert mc.prompt_tokens is None
        assert mc.completion_tokens is None
        assert mc.total_tokens is None

    def test_provider_blank_raises(self) -> None:
        with pytest.raises(ValueError, match="provider 不能为空白"):
            ModelCall(
                provider="   ",
                model="glm-5.2",
                model_role=ModelRole.STANDARD,
                prompt_version="v1",
                operation="op",
                status=ModelCallStatus.SUCCEEDED,
                schema_valid=True,
                latency_ms=100,
            )

    def test_model_role_invalid_raises(self) -> None:
        with pytest.raises(ValueError, match="model_role 必须为 ModelRole"):
            ModelCall(
                provider="zhipu",
                model="glm-5.2",
                model_role="not_enum",  # type: ignore[arg-type]
                prompt_version="v1",
                operation="op",
                status=ModelCallStatus.SUCCEEDED,
                schema_valid=True,
                latency_ms=100,
            )

    def test_schema_valid_not_bool_raises(self) -> None:
        with pytest.raises(ValueError, match="schema_valid 必须为 bool"):
            ModelCall(
                provider="zhipu",
                model="glm-5.2",
                model_role=ModelRole.STANDARD,
                prompt_version="v1",
                operation="op",
                status=ModelCallStatus.SUCCEEDED,
                schema_valid="yes",  # type: ignore[arg-type]
                latency_ms=100,
            )

    def test_timezone_aware_created_at_ok(self) -> None:
        now = datetime.now(UTC)
        mc = ModelCall(
            provider="zhipu",
            model="glm-5.2",
            model_role=ModelRole.STANDARD,
            prompt_version="v1",
            operation="op",
            status=ModelCallStatus.SUCCEEDED,
            schema_valid=True,
            latency_ms=100,
            created_at=now,
        )
        assert mc.created_at == now

    def test_timezone_naive_created_at_raises(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            ModelCall(
                provider="zhipu",
                model="glm-5.2",
                model_role=ModelRole.STANDARD,
                prompt_version="v1",
                operation="op",
                status=ModelCallStatus.SUCCEEDED,
                schema_valid=True,
                latency_ms=100,
                created_at=datetime(2025, 1, 1),
            )


class TestModelCallImmutable:
    def test_cannot_set_provider(self) -> None:
        mc = ModelCall(
            provider="zhipu",
            model="glm-5.2",
            model_role=ModelRole.STANDARD,
            prompt_version="v1",
            operation="op",
            status=ModelCallStatus.SUCCEEDED,
            schema_valid=True,
            latency_ms=100,
        )
        with pytest.raises(FrozenInstanceError):
            mc.provider = "other"  # type: ignore[misc]


class TestModelCallNoSensitiveData:
    """ModelCall 不应包含 API key、原始 prompt、response 等敏感字段。"""

    def test_no_api_key_field(self) -> None:
        mc = ModelCall(
            provider="zhipu",
            model="glm-5.2",
            model_role=ModelRole.STANDARD,
            prompt_version="v1",
            operation="op",
            status=ModelCallStatus.SUCCEEDED,
            schema_valid=True,
            latency_ms=100,
        )
        assert not hasattr(mc, "api_key")
        assert not hasattr(mc, "raw_prompt")
        assert not hasattr(mc, "raw_response")
        assert not hasattr(mc, "messages")

    def test_no_token_or_lease_field(self) -> None:
        mc = ModelCall(
            provider="zhipu",
            model="glm-5.2",
            model_role=ModelRole.STANDARD,
            prompt_version="v1",
            operation="op",
            status=ModelCallStatus.SUCCEEDED,
            schema_valid=True,
            latency_ms=100,
        )
        assert not hasattr(mc, "processing_token")
        assert not hasattr(mc, "lease_token")
