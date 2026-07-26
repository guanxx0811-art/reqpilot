"""DocumentVersionRepository SQLAlchemy 实现。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from reqpilot.domain.document_versions.entity import DocumentVersion
from reqpilot.domain.document_versions.state import (
    assert_can_begin_index,
    assert_can_begin_parse,
    assert_index_transition,
    assert_parse_transition,
)
from reqpilot.domain.enums import DocumentType, IndexStatus, ParseStatus, SourceKind
from reqpilot.domain.errors import (
    ConflictError,
    IllegalStateTransitionError,
    NotFoundError,
    StaleProcessingConflictError,
)
from reqpilot.infrastructure.database.models.document_version import DocumentVersionRecord

_VERSION_NUMBER_UNIQUE_CONSTRAINT = "document_versions_document_id_version_number_unique"
_ERROR_MAX_LEN = 512


class SqlAlchemyDocumentVersionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, version: DocumentVersion) -> DocumentVersion:
        record = DocumentVersionRecord(
            id=version.id,
            project_id=version.project_id,
            document_id=version.document_id,
            version_number=version.version_number,
            filename=version.filename,
            document_type=version.document_type.value,
            source_kind=version.source_kind.value,
            document_date=version.document_date,
            content_hash=version.content_hash,
            storage_path=version.storage_path,
            parse_status=version.parse_status.value,
            index_status=version.index_status.value,
        )
        self._session.add(record)
        try:
            self._session.flush()
        except IntegrityError as exc:
            if _constraint_name(exc) == _VERSION_NUMBER_UNIQUE_CONSTRAINT:
                raise ConflictError("version_number 冲突") from exc
            raise
        return _to_entity(record)

    def get_by_id(
        self, project_id: UUID, document_id: UUID, version_id: UUID
    ) -> DocumentVersion | None:
        stmt = select(DocumentVersionRecord).where(
            DocumentVersionRecord.project_id == project_id,
            DocumentVersionRecord.document_id == document_id,
            DocumentVersionRecord.id == version_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _to_entity(record) if record else None

    def list_by_document(self, project_id: UUID, document_id: UUID) -> Sequence[DocumentVersion]:
        stmt = (
            select(DocumentVersionRecord)
            .where(
                DocumentVersionRecord.project_id == project_id,
                DocumentVersionRecord.document_id == document_id,
            )
            .order_by(DocumentVersionRecord.version_number.asc())
        )
        records = self._session.execute(stmt).scalars().all()
        return [_to_entity(r) for r in records]

    def max_version_number(self, project_id: UUID, document_id: UUID) -> int:
        stmt = select(func.max(DocumentVersionRecord.version_number)).where(
            DocumentVersionRecord.project_id == project_id,
            DocumentVersionRecord.document_id == document_id,
        )
        result = self._session.execute(stmt).scalar_one()
        return int(result) if result is not None else 0

    # ---- 解析状态方法 ----

    def begin_parse(self, project_id: UUID, document_id: UUID, version_id: UUID) -> DocumentVersion:
        record = self._get_for_update(project_id, document_id, version_id)
        assert_can_begin_parse(ParseStatus(record.parse_status), IndexStatus(record.index_status))
        record.parse_status = ParseStatus.PARSING.value
        record.processing_token = uuid4()
        record.processing_started_at = datetime.now(UTC)
        record.parse_error = None
        self._session.flush()
        return _to_entity(record)

    def complete_parse(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
    ) -> DocumentVersion:
        record = self._get_for_update(project_id, document_id, version_id)
        self._assert_token(record, expected_processing_token)
        assert_parse_transition(ParseStatus(record.parse_status), ParseStatus.READY)
        record.parse_status = ParseStatus.READY.value
        record.processing_token = None
        record.processing_started_at = None
        record.parse_error = None
        self._session.flush()
        return _to_entity(record)

    def fail_parse(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
        parse_error: str,
    ) -> DocumentVersion:
        record = self._get_for_update(project_id, document_id, version_id)
        self._assert_token(record, expected_processing_token)
        assert_parse_transition(ParseStatus(record.parse_status), ParseStatus.FAILED)
        record.parse_status = ParseStatus.FAILED.value
        record.parse_error = _clean_error(parse_error)
        record.processing_token = None
        record.processing_started_at = None
        self._session.flush()
        return _to_entity(record)

    def mark_needs_ocr(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
    ) -> DocumentVersion:
        record = self._get_for_update(project_id, document_id, version_id)
        self._assert_token(record, expected_processing_token)
        assert_parse_transition(ParseStatus(record.parse_status), ParseStatus.NEEDS_OCR)
        record.parse_status = ParseStatus.NEEDS_OCR.value
        record.processing_token = None
        record.processing_started_at = None
        record.parse_error = None
        self._session.flush()
        return _to_entity(record)

    # ---- 索引状态方法 ----

    def begin_index(self, project_id: UUID, document_id: UUID, version_id: UUID) -> DocumentVersion:
        record = self._get_for_update(project_id, document_id, version_id)
        assert_can_begin_index(ParseStatus(record.parse_status), IndexStatus(record.index_status))
        record.index_status = IndexStatus.INDEXING.value
        record.processing_token = uuid4()
        record.processing_started_at = datetime.now(UTC)
        record.index_error = None
        self._session.flush()
        return _to_entity(record)

    def complete_index(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
    ) -> DocumentVersion:
        record = self._get_for_update(project_id, document_id, version_id)
        self._assert_token(record, expected_processing_token)
        assert_index_transition(IndexStatus(record.index_status), IndexStatus.READY)
        record.index_status = IndexStatus.READY.value
        record.processing_token = None
        record.processing_started_at = None
        record.index_error = None
        self._session.flush()
        return _to_entity(record)

    def fail_index(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
        index_error: str,
    ) -> DocumentVersion:
        record = self._get_for_update(project_id, document_id, version_id)
        self._assert_token(record, expected_processing_token)
        assert_index_transition(IndexStatus(record.index_status), IndexStatus.FAILED)
        record.index_status = IndexStatus.FAILED.value
        record.index_error = _clean_error(index_error)
        record.processing_token = None
        record.processing_started_at = None
        self._session.flush()
        return _to_entity(record)

    def reset_index(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID | None = None,
    ) -> DocumentVersion:
        record = self._get_for_update(project_id, document_id, version_id)
        index_status = IndexStatus(record.index_status)
        # 1. parse 活动时始终拒绝，避免清除属于活动 parse 的 token。
        if record.parse_status == ParseStatus.PARSING.value:
            raise IllegalStateTransitionError("parse 处于活动状态，不能 reset index")
        # 2/3. 按当前 index 状态校验 expected_processing_token。
        if index_status is IndexStatus.INDEXING:
            # 活动索引任务：必须提供与当前一致的 token，不允许旧任务重置新任务。
            current = record.processing_token
            if (
                expected_processing_token is None
                or current is None
                or current != expected_processing_token
            ):
                raise StaleProcessingConflictError("reset_index token 不匹配，拒绝重置")
        else:
            # 非活动索引状态（ready/failed）：当前 token 必须为 None，expected 也必须为 None。
            if record.processing_token is not None or expected_processing_token is not None:
                raise StaleProcessingConflictError("非活动 index 状态下 reset_index 收到非空 token")
        assert_index_transition(index_status, IndexStatus.NOT_INDEXED)
        # 4. 成功重置。
        record.index_status = IndexStatus.NOT_INDEXED.value
        record.index_error = None
        record.processing_token = None
        record.processing_started_at = None
        self._session.flush()
        return _to_entity(record)

    # ---- B4 摄入编排方法 ----

    def get_by_version_id(self, version_id: UUID) -> DocumentVersion | None:
        stmt = select(DocumentVersionRecord).where(DocumentVersionRecord.id == version_id)
        record = self._session.execute(stmt).scalar_one_or_none()
        return _to_entity(record) if record else None

    def claim_for_ingestion(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        new_processing_token: UUID,
        stale_before: datetime,
    ) -> bool:
        record = self._get_for_update(project_id, document_id, version_id)
        parse_status = ParseStatus(record.parse_status)
        if parse_status in (ParseStatus.PENDING, ParseStatus.FAILED, ParseStatus.NEEDS_OCR):
            if record.index_status != IndexStatus.NOT_INDEXED.value:
                return False
            record.parse_status = ParseStatus.PARSING.value
            record.processing_token = new_processing_token
            record.processing_started_at = datetime.now(UTC)
            record.parse_error = None
            self._session.flush()
            return True
        if parse_status is ParseStatus.PARSING and self._is_stale(record, stale_before):
            record.processing_token = new_processing_token
            record.processing_started_at = datetime.now(UTC)
            self._session.flush()
            return True
        return False

    def complete_parse_and_begin_index(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
    ) -> bool:
        record = self._get_for_update(project_id, document_id, version_id)
        if record.processing_token != expected_processing_token:
            return False
        if record.parse_status != ParseStatus.PARSING.value:
            return False
        if record.index_status != IndexStatus.NOT_INDEXED.value:
            return False
        record.parse_status = ParseStatus.READY.value
        record.index_status = IndexStatus.INDEXING.value
        record.processing_started_at = datetime.now(UTC)
        record.parse_error = None
        self._session.flush()
        return True

    def claim_for_index_retry(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        new_processing_token: UUID,
        stale_before: datetime,
    ) -> bool:
        record = self._get_for_update(project_id, document_id, version_id)
        if record.parse_status != ParseStatus.READY.value:
            return False
        index_status = IndexStatus(record.index_status)
        if index_status in (IndexStatus.NOT_INDEXED, IndexStatus.FAILED):
            record.index_status = IndexStatus.INDEXING.value
            record.processing_token = new_processing_token
            record.processing_started_at = datetime.now(UTC)
            record.index_error = None
            self._session.flush()
            return True
        if index_status is IndexStatus.INDEXING and self._is_stale(record, stale_before):
            record.processing_token = new_processing_token
            record.processing_started_at = datetime.now(UTC)
            self._session.flush()
            return True
        return False

    def complete_parse_needs_ocr(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        expected_processing_token: UUID,
    ) -> DocumentVersion:
        record = self._get_for_update(project_id, document_id, version_id)
        self._assert_token(record, expected_processing_token)
        assert_parse_transition(ParseStatus(record.parse_status), ParseStatus.NEEDS_OCR)
        record.parse_status = ParseStatus.NEEDS_OCR.value
        record.index_status = IndexStatus.NOT_INDEXED.value
        record.processing_token = None
        record.processing_started_at = None
        record.parse_error = None
        self._session.flush()
        return _to_entity(record)

    def mark_storage_write_failed(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
    ) -> bool:
        """Storage 失败补偿：仅 PENDING/NOT_INDEXED/token/path 均为初始态时成功。"""
        stmt = (
            select(DocumentVersionRecord)
            .where(
                DocumentVersionRecord.project_id == project_id,
                DocumentVersionRecord.document_id == document_id,
                DocumentVersionRecord.id == version_id,
                DocumentVersionRecord.parse_status == ParseStatus.PENDING.value,
                DocumentVersionRecord.index_status == IndexStatus.NOT_INDEXED.value,
                DocumentVersionRecord.processing_token.is_(None),
                DocumentVersionRecord.storage_path.is_(None),
            )
            .with_for_update()
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            return False
        assert_parse_transition(ParseStatus(record.parse_status), ParseStatus.FAILED)
        record.parse_status = ParseStatus.FAILED.value
        record.parse_error = "storage_write_failed"
        record.processing_started_at = None
        self._session.flush()
        return True

    def set_storage_path(
        self,
        project_id: UUID,
        document_id: UUID,
        version_id: UUID,
        storage_path: str,
        content_hash: str,
    ) -> bool:
        """CAS 写入 storage_path，仅初始 PENDING/NOT_INDEXED 态成功。"""
        stmt = (
            select(DocumentVersionRecord)
            .where(
                DocumentVersionRecord.project_id == project_id,
                DocumentVersionRecord.document_id == document_id,
                DocumentVersionRecord.id == version_id,
                DocumentVersionRecord.parse_status == ParseStatus.PENDING.value,
                DocumentVersionRecord.index_status == IndexStatus.NOT_INDEXED.value,
                DocumentVersionRecord.processing_token.is_(None),
                DocumentVersionRecord.storage_path.is_(None),
            )
            .with_for_update()
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            return False
        record.storage_path = storage_path
        record.content_hash = content_hash
        self._session.flush()
        return True

    @staticmethod
    def _is_stale(record: DocumentVersionRecord, stale_before: datetime) -> bool:
        started = record.processing_started_at
        return started is not None and started < stale_before

    # ---- 内部辅助 ----

    def _get_for_update(
        self, project_id: UUID, document_id: UUID, version_id: UUID
    ) -> DocumentVersionRecord:
        """SELECT FOR UPDATE 定位版本，找不到抛 NotFoundError。"""
        stmt = (
            select(DocumentVersionRecord)
            .where(
                DocumentVersionRecord.project_id == project_id,
                DocumentVersionRecord.document_id == document_id,
                DocumentVersionRecord.id == version_id,
            )
            .with_for_update()
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            raise NotFoundError(f"Version {version_id} 不存在")
        return record

    @staticmethod
    def _assert_token(record: DocumentVersionRecord, expected: UUID) -> None:
        """校验当前 processing_token 与 expected 一致，否则视为陈旧覆盖。"""
        current = record.processing_token
        if current is None or current != expected:
            raise StaleProcessingConflictError("processing_token 不匹配，状态已被新任务覆盖")


def _clean_error(value: str | None) -> str | None:
    """清洗错误信息：strip 并截断，避免保存长 traceback/原文/绝对路径。

    调用方应传入稳定错误码或短描述，而非原始异常文本。
    """
    if value is None:
        return None
    return value.strip()[:_ERROR_MAX_LEN]


def _to_entity(record: DocumentVersionRecord) -> DocumentVersion:
    return DocumentVersion(
        id=record.id,
        project_id=record.project_id,
        document_id=record.document_id,
        version_number=record.version_number,
        filename=record.filename,
        document_type=DocumentType(record.document_type),
        source_kind=SourceKind(record.source_kind),
        document_date=record.document_date,
        content_hash=record.content_hash,
        storage_path=record.storage_path,
        parse_status=ParseStatus(record.parse_status),
        parse_error=record.parse_error,
        index_status=IndexStatus(record.index_status),
        index_error=record.index_error,
        processing_started_at=record.processing_started_at,
        processing_token=record.processing_token,
        created_at=record.created_at,
    )


def _constraint_name(exc: IntegrityError) -> str | None:
    """从 IntegrityError 的 PostgreSQL diagnostic 读取约束名。

    优先按 psycopg 3 的 ``orig.diag.constraint_name`` 读取；不匹配错误消息文本，
    也不根据 "duplicate" 等关键字判断。diag 或 constraint_name 不存在时返回 None。
    """
    diag = getattr(exc.orig, "diag", None)
    if diag is None:
        return None
    name = getattr(diag, "constraint_name", None)
    if isinstance(name, str):
        return name
    return None
