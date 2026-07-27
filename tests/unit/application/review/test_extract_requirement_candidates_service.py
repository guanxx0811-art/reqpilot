"""ExtractRequirementCandidatesService 单元测试——使用 fake prepare evidence 与
fake model gateway。"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID, uuid4

import pytest
from pydantic import BaseModel

from reqpilot.application.ai.citation_mapping import (
    CitationCatalog,
)
from reqpilot.application.ai.schemas import (
    RequirementCandidateSchema,
    RequirementExtractionOutput,
    RequirementType,
)
from reqpilot.application.review.extract_requirement_candidates_service import (
    _EMPTY_EVIDENCE_REASON,
    ExtractRequirementCandidatesInput,
    ExtractRequirementCandidatesService,
)
from reqpilot.application.review.prepare_review_evidence_service import (
    PreparedEvidence,
    PrepareReviewEvidenceInput,
)
from reqpilot.domain.errors import ModelConfigurationError, ModelSchemaValidationError
from reqpilot.domain.evidence.entity import Evidence
from reqpilot.domain.modeling import ModelCallContext, ModelMessage, ModelMessageRole

# ------------------------------------------------------------------ #
# 共享工厂
# ------------------------------------------------------------------ #


def _make_evidence(
    chunk_id: UUID | None = None,
    text: str = "evidence text",
    project_id: UUID | None = None,
    review_run_id: UUID | None = None,
) -> Evidence:
    return Evidence(
        id=uuid4(),
        project_id=project_id or uuid4(),
        review_run_id=review_run_id or uuid4(),
        document_id=uuid4(),
        document_version_id=uuid4(),
        chunk_id=chunk_id or uuid4(),
        chunk_index=0,
        text_snapshot=text,
        reference_snapshot="doc.pdf · page:1",
        source_type="pdf",
    )


def _make_citation_catalog(
    evidence_list: Sequence[Evidence],
    project_id: UUID | None = None,
    review_run_id: UUID | None = None,
) -> CitationCatalog:
    return CitationCatalog.from_evidence_list(
        evidence_list,
        project_id=project_id or uuid4(),
        review_run_id=review_run_id or uuid4(),
    )


def _make_model_output(
    candidates: list[RequirementCandidateSchema] | None = None,
    evidence_sufficient: bool = True,
    insufficient_reason: str | None = None,
) -> RequirementExtractionOutput:
    return RequirementExtractionOutput(
        candidates=candidates or [],
        evidence_sufficient=evidence_sufficient,
        insufficient_evidence_reason=insufficient_reason,
    )


def _make_candidate_schema(
    title: str = "用户登录",
    citation_ids: list[str] | None = None,
) -> RequirementCandidateSchema:
    return RequirementCandidateSchema(
        title=title,
        requirement_type=RequirementType.FUNCTIONAL,
        citation_ids=citation_ids or ["E1"],
    )


# ------------------------------------------------------------------ #
# Stub PrepareReviewEvidenceService
# ------------------------------------------------------------------ #


class _StubPrepareEvidence:
    """Stub PrepareReviewEvidenceService——返回预配置 PreparedEvidence，记录调用。"""

    def __init__(self, result: PreparedEvidence | None = None) -> None:
        self._result = result
        self.execute_calls: list[PrepareReviewEvidenceInput] = []

    def execute(self, input: PrepareReviewEvidenceInput) -> PreparedEvidence:
        self.execute_calls.append(input)
        if self._result is not None:
            return self._result
        # 默认返回空 evidence
        return PreparedEvidence(
            canonical_evidence=(),
            citation_catalog=CitationCatalog.from_evidence_list(
                [], input.project_id, input.review_run_id
            ),
            degradations=(),
            selected_document_version_ids=(),
            review_goal=None,
        )


# ------------------------------------------------------------------ #
# Fake ModelGateway（轻量，不用 tests/fakes 完整版）
# ------------------------------------------------------------------ #


class _FakeModelGateway:
    """Fake ModelGateway——返回预配置结果或错误，记录每次调用。"""

    def __init__(
        self,
        result: BaseModel | None = None,
        error: Exception | None = None,
    ) -> None:
        self._result = result
        self._error = error
        self.calls: list[dict[str, object]] = []

    def generate_structured(
        self,
        *,
        role,
        messages: Sequence[ModelMessage],
        output_schema: type,
        context: ModelCallContext,
    ):
        self.calls.append(
            {
                "role": role,
                "messages": list(messages),
                "output_schema": output_schema,
                "context": context,
            }
        )
        if self._error is not None:
            raise self._error
        if self._result is None:
            raise RuntimeError("FakeModelGateway 未配置 result")
        if not isinstance(self._result, output_schema):
            raise ModelSchemaValidationError(
                f"类型不匹配: {type(self._result).__name__} vs {output_schema.__name__}"
            )
        return self._result


# ------------------------------------------------------------------ #
# 测试
# ------------------------------------------------------------------ #


class TestInputValidation:
    def test_input_rejects_non_uuid_project_id(self) -> None:
        with pytest.raises(ValueError, match="project_id"):
            ExtractRequirementCandidatesInput(
                project_id="not-a-uuid",  # type: ignore[arg-type]
                review_run_id=uuid4(),
            )

    def test_input_rejects_non_uuid_review_run_id(self) -> None:
        with pytest.raises(ValueError, match="review_run_id"):
            ExtractRequirementCandidatesInput(
                project_id=uuid4(),
                review_run_id="not-a-uuid",  # type: ignore[arg-type]
            )


class TestEmptyEvidence:
    def test_empty_evidence_does_not_call_model_gateway(self) -> None:
        pid = uuid4()
        rid = uuid4()
        stub_prepare = _StubPrepareEvidence()
        fake_gw = _FakeModelGateway(result=_make_model_output(candidates=[]))
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        result = service.execute(
            ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid)
        )

        assert len(fake_gw.calls) == 0
        assert result.candidate_catalog.evidence_sufficient is False
        assert result.candidate_catalog.candidates == ()
        assert result.candidate_catalog.insufficient_evidence_reason == _EMPTY_EVIDENCE_REASON
        assert result.canonical_evidence == ()

    def test_empty_evidence_reason_is_non_empty(self) -> None:
        pid = uuid4()
        rid = uuid4()
        stub_prepare = _StubPrepareEvidence()
        fake_gw = _FakeModelGateway(result=_make_model_output(candidates=[]))
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        result = service.execute(
            ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid)
        )

        assert result.candidate_catalog.insufficient_evidence_reason
        assert len(result.candidate_catalog.insufficient_evidence_reason.strip()) > 0

    def test_empty_evidence_preserves_selected_ids(self) -> None:
        pid = uuid4()
        rid = uuid4()
        dv_ids = (uuid4(), uuid4())
        _make_evidence(project_id=pid, review_run_id=rid)
        prepared = PreparedEvidence(
            canonical_evidence=(),
            citation_catalog=_make_citation_catalog([], pid, rid),
            degradations=(),
            selected_document_version_ids=dv_ids,
            review_goal=None,
        )
        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(result=_make_model_output(candidates=[]))
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        result = service.execute(
            ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid)
        )

        assert result.selected_document_version_ids == dv_ids


class TestNormalExtraction:
    def test_normal_extraction_flow(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid, text="需要邮箱登录")
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal="分析认证需求",
        )
        model_output = _make_model_output(
            candidates=[_make_candidate_schema(title="邮箱登录", citation_ids=["E1"])]
        )

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(result=model_output)
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        result = service.execute(
            ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid)
        )

        assert len(fake_gw.calls) == 1
        call = fake_gw.calls[0]
        assert call["role"].value == "standard"
        assert call["output_schema"] is RequirementExtractionOutput
        assert isinstance(call["context"], ModelCallContext)
        assert call["context"].operation == "requirement_extraction"
        assert result.candidate_catalog.evidence_sufficient is True
        assert len(result.candidate_catalog.candidates) == 1
        assert result.candidate_catalog.candidates[0].title == "邮箱登录"

    def test_model_role_is_standard(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal=None,
        )
        model_output = _make_model_output(candidates=[_make_candidate_schema()])

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(result=model_output)
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        service.execute(ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid))

        assert fake_gw.calls[0]["role"].value == "standard"

    def test_messages_are_system_then_user(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid, text="需求文本")
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal="T",
        )
        model_output = _make_model_output(candidates=[_make_candidate_schema()])

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(result=model_output)
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        service.execute(ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid))

        msgs = fake_gw.calls[0]["messages"]
        assert len(msgs) == 2
        assert msgs[0].role is ModelMessageRole.SYSTEM
        assert msgs[1].role is ModelMessageRole.USER

    def test_model_context_has_correct_fields(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal=None,
        )
        model_output = _make_model_output(candidates=[_make_candidate_schema()])

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(result=model_output)
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        service.execute(ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid))

        ctx = fake_gw.calls[0]["context"]
        assert ctx.operation == "requirement_extraction"
        assert ctx.prompt_version == "requirement_extraction_v1"
        assert ctx.project_id == pid

    def test_prompt_does_not_contain_internal_uuids(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid, text="text")
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal="T",
        )
        model_output = _make_model_output(candidates=[_make_candidate_schema()])

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(result=model_output)
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        service.execute(ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid))

        # USER 消息中不应包含 Evidence UUID 或 document/version UUID
        user_msg = fake_gw.calls[0]["messages"][1]
        assert str(ev.id) not in user_msg.content
        assert str(ev.document_id) not in user_msg.content
        assert str(ev.document_version_id) not in user_msg.content
        assert str(ev.chunk_id) not in user_msg.content
        assert str(ev.review_run_id) not in user_msg.content

    def test_candidate_catalog_generated_correctly(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid, text="text")
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal=None,
        )
        model_output = _make_model_output(
            candidates=[
                _make_candidate_schema(title="需求A", citation_ids=["E1"]),
                _make_candidate_schema(title="需求B", citation_ids=["E1"]),
            ]
        )

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(result=model_output)
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        result = service.execute(
            ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid)
        )

        assert len(result.candidate_catalog.candidates) == 2
        assert str(result.candidate_catalog.candidates[0].handle) == "R1"
        assert str(result.candidate_catalog.candidates[1].handle) == "R2"

    def test_evidence_insufficient_model_output(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal=None,
        )
        model_output = _make_model_output(
            candidates=[],
            evidence_sufficient=False,
            insufficient_reason="证据不足以提取需求",
        )

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(result=model_output)
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        result = service.execute(
            ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid)
        )

        assert result.candidate_catalog.evidence_sufficient is False
        assert result.candidate_catalog.candidates == ()

    def test_sufficient_empty_candidates_valid(self) -> None:
        """证据充分但未发现需求——模型合法输出。"""
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal=None,
        )
        model_output = _make_model_output(candidates=[], evidence_sufficient=True)

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(result=model_output)
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        result = service.execute(
            ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid)
        )

        assert result.candidate_catalog.evidence_sufficient is True
        assert result.candidate_catalog.candidates == ()


class TestModelErrors:
    def test_transient_error_propagated(self) -> None:
        from reqpilot.domain.errors import ModelTransientError

        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal=None,
        )

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(error=ModelTransientError("transient failure"))
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        with pytest.raises(ModelTransientError, match="transient failure"):
            service.execute(ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid))

    def test_rate_limit_error_propagated(self) -> None:
        from reqpilot.domain.errors import ModelRateLimitError

        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal=None,
        )

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(error=ModelRateLimitError("rate limited"))
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        with pytest.raises(ModelRateLimitError, match="rate limited"):
            service.execute(ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid))

    def test_configuration_error_propagated(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal=None,
        )

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(error=ModelConfigurationError("no api key"))
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        with pytest.raises(ModelConfigurationError, match="no api key"):
            service.execute(ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid))

    def test_schema_validation_error_propagated(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal=None,
        )

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(error=ModelSchemaValidationError("schema mismatch"))
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        with pytest.raises(ModelSchemaValidationError, match="schema mismatch"):
            service.execute(ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid))

    def test_model_failure_evidence_still_present(self) -> None:
        """模型失败时，已提交的 Evidence 仍在结果中不可得——异常已传播。"""
        from reqpilot.domain.errors import ModelTransientError

        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal=None,
        )

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(error=ModelTransientError("transient failure"))
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        # 模型失败 → 异常传播，不返回结果
        with pytest.raises(ModelTransientError):
            service.execute(ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid))

        # prepare evidence 被调用了一次（Evidence 已持久化）
        assert len(stub_prepare.execute_calls) == 1


class TestServiceBoundaries:
    def test_raw_model_output_not_exposed(self) -> None:
        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid)
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal=None,
        )
        model_output = _make_model_output(candidates=[_make_candidate_schema()])

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(result=model_output)
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        result = service.execute(
            ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid)
        )

        # ExtractionResult 不包含 raw model_output
        assert not hasattr(result, "model_output")
        assert not hasattr(result, "raw_output")

    def test_error_messages_do_not_contain_evidence_text(self) -> None:
        """模型错误消息不应包含 Evidence 正文。"""
        from reqpilot.domain.errors import ModelTransientError

        pid = uuid4()
        rid = uuid4()
        ev = _make_evidence(project_id=pid, review_run_id=rid, text="SECRET_DATA_999")
        catalog = _make_citation_catalog([ev], pid, rid)
        prepared = PreparedEvidence(
            canonical_evidence=(ev,),
            citation_catalog=catalog,
            degradations=(),
            selected_document_version_ids=(uuid4(),),
            review_goal=None,
        )

        stub_prepare = _StubPrepareEvidence(result=prepared)
        fake_gw = _FakeModelGateway(error=ModelTransientError("network error"))
        service = ExtractRequirementCandidatesService(
            prepare_review_evidence_service=stub_prepare,
            model_gateway=fake_gw,
        )

        with pytest.raises(ModelTransientError) as exc_info:
            service.execute(ExtractRequirementCandidatesInput(project_id=pid, review_run_id=rid))

        assert "SECRET_DATA" not in str(exc_info.value)
        assert "999" not in str(exc_info.value)
