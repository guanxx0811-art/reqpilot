"""ConclusionService——人工确认、编辑、废弃、修订采用与澄清解决。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.brainstorm.conclusion_entity import (
    StructuredConclusionItem,
    StructuredConclusionRevision,
)
from reqpilot.domain.brainstorm.conclusion_state import can_confirm
from reqpilot.domain.enums import (
    ChangeSource,
    ConclusionItemStatus,
    ConclusionRevisionStatus,
)
from reqpilot.domain.errors import (
    ConclusionNotFoundError,
    ConclusionRevisionNotFoundError,
    RevisionAlreadyResolvedError,
)


class ConclusionService:
    """结构化结论人工操作服务。"""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    # ── 查询 ──

    def list_items(
        self, session_id: UUID, *, include_discarded: bool = False
    ) -> Sequence[StructuredConclusionItem]:
        with self._uow_factory() as uow:
            return uow.conclusion_items.list_by_session(
                session_id, include_discarded=include_discarded
            )

    def get_item(self, item_id: UUID) -> StructuredConclusionItem:
        with self._uow_factory() as uow:
            item = uow.conclusion_items.get_by_id(item_id)
            if item is None:
                raise ConclusionNotFoundError(f"StructuredConclusionItem {item_id} 不存在")
            return item

    def get_revisions(self, item_id: UUID) -> Sequence[StructuredConclusionRevision]:
        with self._uow_factory() as uow:
            return uow.conclusion_revisions.list_by_item(item_id)

    # ── 用户操作 ──

    def confirm_item(
        self, item_id: UUID, *, expected_row_version: int
    ) -> StructuredConclusionItem:
        """用户确认 AI 建议 → user_confirmation revision + item.status → confirmed。"""
        with self._uow_factory() as uow:
            item = uow.conclusion_items.get_by_id(item_id)
            if item is None:
                raise ConclusionNotFoundError(f"StructuredConclusionItem {item_id} 不存在")
            if not can_confirm(item.status):
                raise ConclusionNotFoundError(
                    f"Item {item_id} status={item.status.value} 不可确认"
                )

            new_rev_num = item.current_revision_number + 1
            rev = StructuredConclusionRevision(
                item_id=item.id,
                revision_number=new_rev_num,
                content_snapshot=item.content,
                status_snapshot=ConclusionItemStatus.CONFIRMED,
                change_source=ChangeSource.USER_CONFIRMATION,
                proposed_by="user",
                resolution_status=ConclusionRevisionStatus.ADOPTED,
            )
            uow.conclusion_revisions.create(rev)

            item.status = ConclusionItemStatus.CONFIRMED
            item.current_revision_number = new_rev_num
            updated = uow.conclusion_items.update(
                item, expected_row_version=expected_row_version
            )
            uow.commit()
            return updated

    def edit_item(
        self,
        item_id: UUID,
        *,
        content: str,
        category: str | None = None,
        expected_row_version: int,
        change_reason: str = "",
    ) -> StructuredConclusionItem:
        """用户编辑结论 → user_edit revision + update item。"""
        with self._uow_factory() as uow:
            item = uow.conclusion_items.get_by_id(item_id)
            if item is None:
                raise ConclusionNotFoundError(f"StructuredConclusionItem {item_id} 不存在")

            new_rev_num = item.current_revision_number + 1
            rev = StructuredConclusionRevision(
                item_id=item.id,
                revision_number=new_rev_num,
                content_snapshot=content,
                status_snapshot=item.status,
                change_source=ChangeSource.USER_EDIT,
                proposed_by="user",
                change_reason=change_reason,
                resolution_status=ConclusionRevisionStatus.ADOPTED,
            )
            uow.conclusion_revisions.create(rev)

            item.content = content
            if category is not None:
                from reqpilot.domain.enums import ConclusionCategory

                item.category = ConclusionCategory(category)
            item.current_revision_number = new_rev_num
            updated = uow.conclusion_items.update(
                item, expected_row_version=expected_row_version
            )
            uow.commit()
            return updated

    def discard_item(
        self, item_id: UUID, *, expected_row_version: int
    ) -> StructuredConclusionItem:
        """用户废弃结论 → user_discard revision + discarded_at 设置。"""
        with self._uow_factory() as uow:
            item = uow.conclusion_items.get_by_id(item_id)
            if item is None:
                raise ConclusionNotFoundError(f"StructuredConclusionItem {item_id} 不存在")

            new_rev_num = item.current_revision_number + 1
            rev = StructuredConclusionRevision(
                item_id=item.id,
                revision_number=new_rev_num,
                content_snapshot=item.content,
                status_snapshot=item.status,
                change_source=ChangeSource.USER_DISCARD,
                proposed_by="user",
                resolution_status=ConclusionRevisionStatus.ADOPTED,
            )
            uow.conclusion_revisions.create(rev)

            item.current_revision_number = new_rev_num
            item.discarded_at = datetime.now(UTC)
            updated = uow.conclusion_items.update(
                item, expected_row_version=expected_row_version
            )
            uow.commit()
            return updated

    def adopt_revision(
        self, revision_id: UUID, *, item_expected_row_version: int
    ) -> StructuredConclusionItem:
        """用户采用候选修订 → revision adopted + item 更新。"""
        with self._uow_factory() as uow:
            rev = self._find_revision_by_id(uow, revision_id)
            if rev is None:
                raise ConclusionRevisionNotFoundError(
                    f"StructuredConclusionRevision {revision_id} 不存在"
                )
            if rev.resolution_status != ConclusionRevisionStatus.PROPOSED:
                raise RevisionAlreadyResolvedError(
                    f"Revision {revision_id} 已被 {rev.resolution_status.value}，不可重复操作"
                )

            item = uow.conclusion_items.get_by_id(rev.item_id)
            if item is None:
                raise ConclusionNotFoundError(f"StructuredConclusionItem {rev.item_id} 不存在")

            item.content = rev.content_snapshot
            item.status = rev.status_snapshot
            item.source_refs = list(rev.source_refs_snapshot)
            item.current_revision_number = rev.revision_number

            rev.resolution_status = ConclusionRevisionStatus.ADOPTED
            rev.adopted_at = datetime.now(UTC)
            uow.conclusion_revisions.update_resolution(rev)

            updated = uow.conclusion_items.update(
                item, expected_row_version=item_expected_row_version
            )
            uow.commit()
            return updated

    def reject_revision(self, revision_id: UUID) -> StructuredConclusionRevision:
        """用户拒绝候选修订 → revision rejected。"""
        with self._uow_factory() as uow:
            rev = self._find_revision_by_id(uow, revision_id)
            if rev is None:
                raise ConclusionRevisionNotFoundError(
                    f"StructuredConclusionRevision {revision_id} 不存在"
                )
            rev.resolution_status = ConclusionRevisionStatus.REJECTED
            rev.rejected_at = datetime.now(UTC)
            updated = uow.conclusion_revisions.update_resolution(rev)
            uow.commit()
            return updated

    def resolve_clarification(
        self,
        item_id: UUID,
        *,
        resolution_content: str,
        expected_row_version: int,
    ) -> StructuredConclusionItem:
        """用户解决待澄清项 → item.status → confirmed + clarification_resolution revision。"""
        with self._uow_factory() as uow:
            item = uow.conclusion_items.get_by_id(item_id)
            if item is None:
                raise ConclusionNotFoundError(f"StructuredConclusionItem {item_id} 不存在")
            if item.status != ConclusionItemStatus.NEEDS_CLARIFICATION:
                raise ConclusionNotFoundError(
                    f"Item {item_id} status={item.status.value}，不是待澄清状态"
                )

            new_rev_num = item.current_revision_number + 1
            rev = StructuredConclusionRevision(
                item_id=item.id,
                revision_number=new_rev_num,
                content_snapshot=resolution_content,
                status_snapshot=ConclusionItemStatus.CONFIRMED,
                change_source=ChangeSource.CLARIFICATION_RESOLUTION,
                proposed_by="user",
                resolution_status=ConclusionRevisionStatus.ADOPTED,
            )
            uow.conclusion_revisions.create(rev)

            item.content = resolution_content
            item.status = ConclusionItemStatus.CONFIRMED
            item.current_revision_number = new_rev_num
            updated = uow.conclusion_items.update(
                item, expected_row_version=expected_row_version
            )
            uow.commit()
            return updated

    # ── helpers ──

    def _find_revision_by_id(
        self, uow: UnitOfWork, revision_id: UUID
    ) -> StructuredConclusionRevision | None:
        """通过 revision id 查找 revision。"""
        return uow.conclusion_revisions.get_by_id(revision_id)
