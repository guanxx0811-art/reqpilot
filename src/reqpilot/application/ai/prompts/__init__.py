"""Phase 5 Prompt Builders——纯函数，不访问数据库、网络或模型。"""

from reqpilot.application.ai.prompts.requirement_extraction import (
    DEFAULT_REQUIREMENT_EXTRACTION_GOAL,
    REQUIREMENT_EXTRACTION_PROMPT_VERSION,
    build_requirement_extraction_messages,
)

__all__ = [
    "DEFAULT_REQUIREMENT_EXTRACTION_GOAL",
    "REQUIREMENT_EXTRACTION_PROMPT_VERSION",
    "build_requirement_extraction_messages",
]
