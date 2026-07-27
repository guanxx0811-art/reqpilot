"""Requirement Extraction Prompt Builder 测试。"""

from __future__ import annotations

import re
from uuid import uuid4

import pytest

from reqpilot.application.ai.citation_mapping import CitationHandle, PromptCitation
from reqpilot.application.ai.prompts.requirement_extraction import (
    REQUIREMENT_EXTRACTION_PROMPT_VERSION,
    build_requirement_extraction_messages,
)
from reqpilot.domain.errors import ValidationError
from reqpilot.domain.modeling import ModelMessage, ModelMessageRole

_UUID_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)


def _make_item(handle: str, text: str = "evidence text") -> PromptCitation:
    return PromptCitation(
        handle=CitationHandle(handle),
        text_snapshot=text,
        reference_snapshot=f"doc:{uuid4()} · v:{uuid4()} · page:1",
    )


def _assert_no_uuids(content: str) -> None:
    assert not _UUID_RE.findall(content), f"消息内容包含 UUID: {_UUID_RE.findall(content)}"


class TestBasicOutput:
    def test_returns_two_messages(self) -> None:
        s, u = build_requirement_extraction_messages(
            review_goal="测试", prompt_items=[_make_item("E1")]
        )
        assert isinstance(s, ModelMessage)
        assert isinstance(u, ModelMessage)

    def test_first_is_system_second_is_user(self) -> None:
        s, u = build_requirement_extraction_messages(
            review_goal="测试", prompt_items=[_make_item("E1")]
        )
        assert s.role is ModelMessageRole.SYSTEM
        assert u.role is ModelMessageRole.USER

    def test_prompt_version_stable(self) -> None:
        assert REQUIREMENT_EXTRACTION_PROMPT_VERSION == "requirement_extraction_v1"

    def test_deterministic(self) -> None:
        item = _make_item("E1", "相同文本")
        s1, u1 = build_requirement_extraction_messages(review_goal="目标", prompt_items=[item])
        s2, u2 = build_requirement_extraction_messages(review_goal="目标", prompt_items=[item])
        assert s1.content == s2.content
        assert u1.content == u2.content


class TestReviewGoal:
    def test_goal_in_user_message(self) -> None:
        _, u = build_requirement_extraction_messages(
            review_goal="分析认证需求", prompt_items=[_make_item("E1")]
        )
        assert "分析认证需求" in u.content

    def test_goal_strip(self) -> None:
        _, u = build_requirement_extraction_messages(
            review_goal="  分析认证需求  ", prompt_items=[_make_item("E1")]
        )
        assert "分析认证需求" in u.content
        assert "评审目标：分析认证需求" in u.content

    def test_goal_none_uses_default(self) -> None:
        _, u = build_requirement_extraction_messages(
            review_goal=None, prompt_items=[_make_item("E1")]
        )
        assert "从所给证据中提取" in u.content
        assert "None" not in u.content

    def test_goal_blank_rejected(self) -> None:
        with pytest.raises(ValidationError, match="不能为空白"):
            build_requirement_extraction_messages(
                review_goal="   ", prompt_items=[_make_item("E1")]
            )

    def test_goal_exceeds_2000_rejected(self) -> None:
        with pytest.raises(ValidationError, match="2000"):
            build_requirement_extraction_messages(
                review_goal="a" * 2001, prompt_items=[_make_item("E1")]
            )


class TestPromptItems:
    def test_empty_rejected(self) -> None:
        with pytest.raises(ValidationError, match="不能为空"):
            build_requirement_extraction_messages(review_goal="T", prompt_items=[])

    def test_exceeds_10_rejected(self) -> None:
        items = [_make_item(f"E{i + 1}") for i in range(11)]
        with pytest.raises(ValidationError, match="10"):
            build_requirement_extraction_messages(review_goal="T", prompt_items=items)

    def test_non_prompt_citation_rejected(self) -> None:
        with pytest.raises(ValidationError, match="PromptCitation"):
            build_requirement_extraction_messages(
                review_goal="T",
                prompt_items=["not a PromptCitation"],  # type: ignore[list-item]
            )

    def test_non_continuous_handles_rejected(self) -> None:
        with pytest.raises(ValidationError, match="handle 必须为"):
            build_requirement_extraction_messages(
                review_goal="T",
                prompt_items=[_make_item("E1"), _make_item("E3")],
            )

    def test_duplicate_handle_rejected(self) -> None:
        with pytest.raises(ValidationError, match="重复"):
            build_requirement_extraction_messages(
                review_goal="T",
                prompt_items=[_make_item("E1"), _make_item("E1")],
            )

    def test_blank_text_rejected(self) -> None:
        # PromptCitation 自身拒绝空白 text_snapshot
        with pytest.raises(ValueError, match="不能为空"):
            _make_item("E1", "   ")


class TestEvidenceInMessage:
    def test_handle_in_user_message(self) -> None:
        _, u = build_requirement_extraction_messages(
            review_goal="T", prompt_items=[_make_item("E1", "用户登录要求")]
        )
        assert "[E1]" in u.content
        assert "用户登录要求" in u.content

    def test_multiple_items_order_preserved(self) -> None:
        items = [
            _make_item("E1", "AAA"),
            _make_item("E2", "BBB"),
            _make_item("E3", "CCC"),
        ]
        _, u = build_requirement_extraction_messages(review_goal="T", prompt_items=items)
        pos_a = u.content.index("AAA")
        pos_b = u.content.index("BBB")
        pos_c = u.content.index("CCC")
        assert pos_a < pos_b < pos_c

    def test_total_chars_exactly_4000_ok(self) -> None:
        items = [_make_item("E1", "a" * 4000)]
        build_requirement_extraction_messages(review_goal="T", prompt_items=items)

    def test_total_chars_exceeds_4000_rejected(self) -> None:
        items = [_make_item("E1", "a" * 4001)]
        with pytest.raises(ValidationError, match="4000"):
            build_requirement_extraction_messages(review_goal="T", prompt_items=items)

    def test_exactly_4000_with_leading_whitespace_rejected(self) -> None:
        """前导空白计入原始字符预算——3999 空格 + 'A' = 4000 合法，
        但 4000 空格 + 'A' = 4001 被拒绝。"""
        items = [_make_item("E1", " " * 3999 + "A")]
        build_requirement_extraction_messages(review_goal="T", prompt_items=items)
        items2 = [_make_item("E1", " " * 4000 + "A")]
        with pytest.raises(ValidationError, match="4000"):
            build_requirement_extraction_messages(review_goal="T", prompt_items=items2)

    def test_raw_text_preserved_in_message(self) -> None:
        """原始 text_snapshot（含空白）按原样进入消息。"""
        items = [_make_item("E1", "  leading")]
        _, u = build_requirement_extraction_messages(review_goal="T", prompt_items=items)
        assert "  leading" in u.content


class TestErrorMessageSafety:
    def test_char_budget_error_does_not_expose_text(self) -> None:
        """超出字符预算的错误消息不含 Evidence 正文。"""
        items = [_make_item("E1", "SECRET_CONTENT" + "x" * 3990)]
        with pytest.raises(ValidationError) as exc_info:
            build_requirement_extraction_messages(review_goal="T", prompt_items=items)
        assert "SECRET_CONTENT" not in str(exc_info.value)

    def test_handle_error_does_not_expose_text(self) -> None:
        """handle 错误消息不泄露 text_snapshot。"""
        items = [_make_item("E1", "SECRET"), _make_item("E3", "OTHER")]
        with pytest.raises(ValidationError) as exc_info:
            build_requirement_extraction_messages(review_goal="T", prompt_items=items)
        assert "SECRET" not in str(exc_info.value)
        assert "OTHER" not in str(exc_info.value)


class TestReferenceSnapshotNotInMessage:
    """reference_snapshot 不进入任何 ModelMessage content。"""

    def test_reference_not_in_user(self) -> None:
        vid = uuid4()
        item = PromptCitation(
            handle=CitationHandle("E1"),
            text_snapshot="evidence text",
            reference_snapshot=f"doc.pdf · version:{vid} · page:2",
        )
        _, u = build_requirement_extraction_messages(review_goal="T", prompt_items=[item])
        assert "doc.pdf" not in u.content
        assert str(vid) not in u.content

    def test_reference_not_in_system(self) -> None:
        vid = uuid4()
        item = PromptCitation(
            handle=CitationHandle("E1"),
            text_snapshot="evidence text",
            reference_snapshot=f"document:{vid} · chunk:0",
        )
        s, _ = build_requirement_extraction_messages(review_goal="T", prompt_items=[item])
        assert str(vid) not in s.content


class TestUUIDLeakPrevention:
    """Prompt Builder 的 UUID 防泄漏契约：

    1. PromptCitation.text_snapshot 不含 UUID（由上游保证）。
    2. PromptCitation.reference_snapshot 可能含 UUID，但不进入消息。
    3. SYSTEM 模板不含 UUID。
    4. 因此最终消息 content 中不应出现任何 UUID。
    """

    def test_no_uuids_in_system(self) -> None:
        s, _ = build_requirement_extraction_messages(
            review_goal="T", prompt_items=[_make_item("E1")]
        )
        _assert_no_uuids(s.content)

    def test_no_uuids_in_user(self) -> None:
        # reference 含 UUID，但不应进入消息
        _, u = build_requirement_extraction_messages(
            review_goal="T",
            prompt_items=[
                PromptCitation(
                    handle=CitationHandle("E1"),
                    text_snapshot="text",
                    reference_snapshot=f"version:{uuid4()}",
                )
            ],
        )
        _assert_no_uuids(u.content)

    def test_handle_not_mistaken_for_uuid(self) -> None:
        """E1 等 handle 格式不是 UUID，正则不应误匹配。"""
        _, u = build_requirement_extraction_messages(
            review_goal="T", prompt_items=[_make_item("E1", "text")]
        )
        assert "[E1]" in u.content


class TestSemanticConstraints:
    def test_no_guess_rule(self) -> None:
        s, _ = build_requirement_extraction_messages(
            review_goal="T", prompt_items=[_make_item("E1")]
        )
        assert "只能依据提供的证据" in s.content

    def test_citation_rule(self) -> None:
        s, _ = build_requirement_extraction_messages(
            review_goal="T", prompt_items=[_make_item("E1")]
        )
        assert "引用至少一个 E handle" in s.content

    def test_insufficient_evidence_rule(self) -> None:
        s, _ = build_requirement_extraction_messages(
            review_goal="T", prompt_items=[_make_item("E1")]
        )
        assert "evidence_sufficient=false" in s.content

    def test_no_uuid_instruction(self) -> None:
        s, _ = build_requirement_extraction_messages(
            review_goal="T", prompt_items=[_make_item("E1")]
        )
        assert "不得生成 UUID" in s.content

    def test_no_r_handle_instruction(self) -> None:
        s, _ = build_requirement_extraction_messages(
            review_goal="T", prompt_items=[_make_item("E1")]
        )
        assert "R handle" in s.content or "origin_key" in s.content
