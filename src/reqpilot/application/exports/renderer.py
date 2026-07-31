"""User Story 导出 Renderer 协议和结果类型。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from reqpilot.domain.brainstorm.export_document import UserStoryExportDocument


@dataclass(slots=True)
class RenderedExport:
    """一次渲染结果——content、media_type、extension。"""

    content: bytes
    media_type: str
    extension: str
    bom: bytes | None = None  # TXT 可能需要 UTF-8 BOM


class UserStoryExportRenderer(Protocol):
    """导出 Renderer 协议——渲染 UserStoryExportDocument 为文件内容。"""

    def render(self, document: UserStoryExportDocument) -> RenderedExport: ...
