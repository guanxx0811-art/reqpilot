"""DocumentVersion Repository 协议。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from reqpilot.domain.document_versions.entity import DocumentVersion


class DocumentVersionRepository(Protocol):
    def create(self, version: DocumentVersion) -> DocumentVersion: ...
    def get_by_id(
        self, project_id: UUID, document_id: UUID, version_id: UUID
    ) -> DocumentVersion | None: ...
    def list_by_document(
        self, project_id: UUID, document_id: UUID
    ) -> Sequence[DocumentVersion]: ...
    def max_version_number(self, project_id: UUID, document_id: UUID) -> int: ...

    # 解析状态方法：均要求 project_id/document_id/version_id 定位。
    # 完成类方法要求 expected_processing_token，与当前 token 一致才允许写回。
    def begin_parse(
        self, project_id: UUID, document_id: UUID, version_id: UUID
    ) -> DocumentVersion: ...
    def complete_parse(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
    ) -> DocumentVersion: ...
    def fail_parse(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
        parse_error: str,
    ) -> DocumentVersion: ...
    def mark_needs_ocr(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
    ) -> DocumentVersion: ...

    # 索引状态方法：reindex 前可用 reset_index 回到 not_indexed。
    def begin_index(
        self, project_id: UUID, document_id: UUID, version_id: UUID
    ) -> DocumentVersion: ...
    def complete_index(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
    ) -> DocumentVersion: ...
    def fail_index(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
        index_error: str,
    ) -> DocumentVersion: ...
    def reset_index(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID | None = None,
    ) -> DocumentVersion: ...

    def get_by_version_id(self, version_id: UUID) -> DocumentVersion | None: ...

    # B4 摄入编排：claim/复合转换使用条件 CAS，返回是否成功；不提交事务。
    def claim_for_ingestion(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        new_processing_token: UUID,
        stale_before: datetime,
    ) -> bool: ...

    def complete_parse_and_begin_index(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
    ) -> bool: ...

    def claim_for_index_retry(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        new_processing_token: UUID,
        stale_before: datetime,
    ) -> bool: ...

    def complete_parse_needs_ocr(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
    ) -> DocumentVersion: ...

    def mark_storage_write_failed(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
    ) -> bool: ...

    def set_storage_path(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        storage_path: str,
        content_hash: str,
    ) -> bool: ...
