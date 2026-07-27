"""Requirement Extraction Prompt Builder——纯函数，不访问外部服务。

模型只看到 E handle + Evidence text + review goal。
reference_snapshot 不进入模型消息（当前可能包含 UUID）。
"""

from __future__ import annotations

from collections.abc import Sequence

from reqpilot.application.ai.citation_mapping import PromptCitation
from reqpilot.domain.errors import ValidationError
from reqpilot.domain.modeling import ModelMessage, ModelMessageRole

REQUIREMENT_EXTRACTION_PROMPT_VERSION = "requirement_extraction_v1"

DEFAULT_REQUIREMENT_EXTRACTION_GOAL = "从所给证据中提取所有明确、可验证的需求。"

_MAX_PROMPT_ITEMS = 10
_MAX_TOTAL_CHARS = 4000
_MAX_GOAL_CHARS = 2000

# ------------------------------------------------------------------ #
# SYSTEM message
# ------------------------------------------------------------------ #

_SYSTEM_TEMPLATE = (
    "你是一个需求分析助手。你的任务是从提供的证据中提取明确、可验证的需求。\n"
    "\n"
    "你必须严格遵循以下规则：\n"
    "\n"
    "1. 只能依据提供的证据。不得使用外部知识或进行猜测。\n"
    "2. 证据以 [E1]、[E2] 等标签标注。每个需求候选必须在 citation_ids 中\n"
    '   引用至少一个 E handle，格式为 ["E1", "E3"]。\n'
    "3. 输出必须符合 JSON 结构，每个候选包含：\n"
    "   - title: 需求标题（1-200 字符）\n"
    "   - requirement_type: functional / business_rule / permission"
    " / non_functional / data / integration\n"
    "   - description: 可选描述\n"
    "   - user_role: 可选用户角色\n"
    "   - scenario: 可选场景\n"
    "   - expected_behavior: 可选预期行为\n"
    "   - business_rules: 可选业务规则列表\n"
    "   - acceptance_criteria: 可选验收标准列表\n"
    "   - risk_level: low / medium / high / critical\n"
    "   - confidence: 0.0-1.0 的置信度（可选）\n"
    '   - citation_ids: 引用的 E handle 列表（格式 ["E1","E3"]）\n'
    "\n"
    "4. 证据充分但未发现需求时，输出空 candidates 并设置 evidence_sufficient=true。\n"
    "5. 证据不足以形成正式需求时，设置 evidence_sufficient=false、candidates=[]，\n"
    "   并提供 insufficient_evidence_reason。\n"
    "6. 不得生成 UUID、项目 ID、R handle、origin_key、\n"
    "   review_run_id、document_id、version_number 或 status。\n"
    "7. 只能输出一个 JSON 对象，不要输出 Markdown、代码块或额外文本。"
)

# ------------------------------------------------------------------ #
# USER message
# ------------------------------------------------------------------ #


def _build_evidence_section(items: Sequence[PromptCitation]) -> str:
    """构造 Evidence 部分：每项仅 [E{n}] + text_snapshot。"""
    lines: list[str] = ["--- 证据 ---", ""]
    for item in items:
        lines.append(f"[{item.handle.value}] {item.text_snapshot}")
        lines.append("")
    return "\n".join(lines)


def _build_user_content(
    review_goal: str | None,
    prompt_items: Sequence[PromptCitation],
) -> str:
    goal = DEFAULT_REQUIREMENT_EXTRACTION_GOAL if review_goal is None else review_goal.strip()
    parts: list[str] = [f"评审目标：{goal}", "", _build_evidence_section(prompt_items)]
    return "\n".join(parts)


# ------------------------------------------------------------------ #
# Public API
# ------------------------------------------------------------------ #


def build_requirement_extraction_messages(
    *,
    review_goal: str | None,
    prompt_items: Sequence[PromptCitation],
) -> tuple[ModelMessage, ModelMessage]:
    """构造需求提取的 SYSTEM + USER 消息对。

    reference_snapshot 不进入消息内容。
    """
    _validate_input(review_goal, prompt_items)

    system = ModelMessage(role=ModelMessageRole.SYSTEM, content=_SYSTEM_TEMPLATE)
    user_content = _build_user_content(review_goal, prompt_items)
    user = ModelMessage(role=ModelMessageRole.USER, content=user_content)

    return system, user


# ------------------------------------------------------------------ #
# Validation
# ------------------------------------------------------------------ #


def _validate_input(
    review_goal: str | None,
    prompt_items: Sequence[PromptCitation],
) -> None:
    if not prompt_items:
        raise ValidationError("prompt_items 不能为空")

    if len(prompt_items) > _MAX_PROMPT_ITEMS:
        raise ValidationError(
            f"prompt_items 最多 {_MAX_PROMPT_ITEMS} 项，实际: {len(prompt_items)}"
        )

    total_chars = 0
    seen_handles: set[str] = set()

    for i, item in enumerate(prompt_items):
        if not isinstance(item, PromptCitation):
            raise ValidationError(f"prompt_items[{i}] 必须为 PromptCitation")

        handle_str = item.handle.value
        if handle_str in seen_handles:
            raise ValidationError(f"prompt_items handle 重复: {handle_str}")
        seen_handles.add(handle_str)

        expected = f"E{i + 1}"
        if handle_str != expected:
            raise ValidationError(f"prompt_items[{i}] handle 必须为 {expected}，实际: {handle_str}")

        if not item.text_snapshot.strip():
            raise ValidationError(f"prompt_items[{i}].text_snapshot 不能为空")
        total_chars += len(item.text_snapshot)

    if total_chars > _MAX_TOTAL_CHARS:
        raise ValidationError(f"Evidence 正文总字符数超过 {_MAX_TOTAL_CHARS}，实际: {total_chars}")

    if review_goal is not None:
        if not isinstance(review_goal, str):
            raise ValidationError("review_goal 必须为 str 或 None")
        goal = review_goal.strip()
        if not goal:
            raise ValidationError("review_goal 如提供则不能为空白")
        if len(goal) > _MAX_GOAL_CHARS:
            raise ValidationError(f"review_goal 最多 {_MAX_GOAL_CHARS} 字符，实际: {len(goal)}")
