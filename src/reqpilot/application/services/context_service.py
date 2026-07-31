"""ContextService——会话上下文选择、资源加载、单轮临时上下文解析。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.brainstorm.context_entity import SessionContextSelection
from reqpilot.domain.brainstorm.entity import BrainstormSession
from reqpilot.domain.enums import ContextResourceType
from reqpilot.domain.errors import (
    ContextResourceNotFoundError,
    ContextResourceProjectMismatchError,
    NotFoundError,
    SessionNotFoundError,
    TemporarySessionContextForbiddenError,
)


class ContextService:
    """会话上下文选择与资源加载服务。"""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    # ── 默认上下文 CRUD ──

    def add_context(
        self,
        session_id: UUID,
        *,
        resource_type: ContextResourceType,
        resource_id: UUID,
        resource_version_id: UUID | None = None,
        display_label: str = "",
    ) -> SessionContextSelection:
        """添加默认上下文——项目会话专有，临时会话硬阻断。"""
        with self._uow_factory() as uow:
            session = _get_session(uow, session_id)

            # 临时会话硬阻断
            if session.project_id is None:
                raise TemporarySessionContextForbiddenError(
                    f"临时会话 {session_id} 不允许添加项目上下文"
                )

            # 验证资源存在且属于会话项目
            self._validate_resource(
                uow,
                project_id=session.project_id,
                resource_type=resource_type,
                resource_id=resource_id,
                resource_version_id=resource_version_id,
            )

            selection = SessionContextSelection(
                session_id=session_id,
                project_id=session.project_id,
                resource_type=resource_type,
                resource_id=resource_id,
                resource_version_id=resource_version_id,
                display_label=display_label,
            )
            created = uow.session_context_selections.create(selection)
            uow.commit()
            return created

    def remove_context(self, session_id: UUID, selection_id: UUID) -> SessionContextSelection:
        """移除默认上下文——软删除，保留历史。"""
        with self._uow_factory() as uow:
            _get_session(uow, session_id)
            removed = uow.session_context_selections.remove(selection_id)
            uow.commit()
            return removed

    def list_active_context(self, session_id: UUID) -> Sequence[SessionContextSelection]:
        """列出当前活跃的默认上下文。"""
        with self._uow_factory() as uow:
            _get_session(uow, session_id)
            return uow.session_context_selections.list_active(session_id)

    # ── 上下文解析 ──

    def resolve_default_context(
        self, session: BrainstormSession
    ) -> tuple[list[SessionContextSelection], bool]:
        """解析会话默认上下文。

        Returns:
            (selections, has_project_access)
            - 临时会话返回 ([], False)
            - 项目会话返回 (active_selections, True)
        """
        if session.project_id is None:
            return [], False

        with self._uow_factory() as uow:
            selections = list(uow.session_context_selections.list_active(session.id))
            return selections, True

    def resolve_turn_context(
        self,
        session: BrainstormSession,
        *,
        turn_context_additions: list[dict[str, object]] | None = None,
        turn_context_exclusions: list[UUID] | None = None,
    ) -> tuple[list[dict[str, object]], list[UUID]]:
        """解析单轮临时上下文——不写入数据库，仅返回本轮有效上下文。

        Returns:
            (effective_additions, excluded_ids)
        """
        additions: list[dict[str, object]] = []
        exclusions: list[UUID] = []

        if turn_context_additions:
            for add in turn_context_additions:
                rid = add.get("resource_id")
                if not isinstance(rid, (str, UUID)):
                    continue
                rid_uuid = UUID(str(rid)) if isinstance(rid, str) else rid
                rtype_str = str(add.get("resource_type", ""))
                if rtype_str not in (
                    ContextResourceType.PROJECT_DOCUMENT.value,
                    ContextResourceType.REQUIREMENT_VERSION.value,
                ):
                    continue

                # 服务端权限验证
                if session.project_id is None:
                    raise TemporarySessionContextForbiddenError(
                        "临时会话不可使用临时上下文追加"
                    )

                with self._uow_factory() as uow:
                    self._validate_resource(
                        uow,
                        project_id=session.project_id,
                        resource_type=ContextResourceType(rtype_str),
                        resource_id=rid_uuid,
                        resource_version_id=None,
                    )
                additions.append(add)

        if turn_context_exclusions:
            exclusions = list(turn_context_exclusions)

        return additions, exclusions

    # ── 资源摘要加载 ──

    def load_context_excerpts(
        self, selections: list[SessionContextSelection]
    ) -> list[dict[str, object]]:
        """加载上下文资源的文本摘要——供 Skill 输入使用。

        不在此阶段做 Qdrant 检索、不做语义搜索。
        文档 excerpt：通过 chunk repository 读取最新版本的前 N 字符。
        RequirementVersion：读取 title + description。
        """
        excerpts: list[dict[str, object]] = []
        with self._uow_factory() as uow:
            for sel in selections:
                entry: dict[str, object] = {
                    "resource_type": sel.resource_type.value,
                    "resource_id": str(sel.resource_id),
                    "display_label": sel.display_label,
                }
                try:
                    if sel.resource_type == ContextResourceType.PROJECT_DOCUMENT:
                        text = self._load_document_excerpt(
                            uow,
                            document_id=sel.resource_id,
                            project_id=sel.project_id,
                            version_id=sel.resource_version_id,
                            max_chars=3000,
                        )
                        entry["excerpt"] = text
                        if sel.resource_version_id:
                            entry["version_id"] = str(sel.resource_version_id)
                    elif sel.resource_type == ContextResourceType.REQUIREMENT_VERSION:
                        text = self._load_requirement_snapshot(
                            uow,
                            requirement_id=sel.resource_id,
                            project_id=sel.project_id,
                            version_id=sel.resource_version_id,
                        )
                        entry["excerpt"] = text
                        if sel.resource_version_id:
                            entry["version_id"] = str(sel.resource_version_id)
                    else:
                        entry["unavailable"] = True
                        entry["reason"] = f"unsupported resource_type: {sel.resource_type.value}"
                except NotFoundError:
                    entry["unavailable"] = True
                    entry["reason"] = "resource not found or not accessible"
                except Exception:
                    entry["unavailable"] = True
                    entry["reason"] = "failed to load excerpt"

                excerpts.append(entry)
        return excerpts

    # ── 内部方法 ──

    def _validate_resource(
        self,
        uow: UnitOfWork,
        *,
        project_id: UUID,
        resource_type: ContextResourceType,
        resource_id: UUID,
        resource_version_id: UUID | None,
    ) -> None:
        """验证资源存在且属于指定项目。"""
        if resource_type == ContextResourceType.PROJECT_DOCUMENT:
            doc = uow.documents.get_by_id(project_id, resource_id)
            if doc is None:
                raise ContextResourceNotFoundError(
                    f"Document {resource_id} 不存在"
                )
            if resource_version_id is not None:
                versions = uow.document_versions.list_by_document(project_id, resource_id)
                if not any(v.id == resource_version_id for v in versions):
                    raise ContextResourceNotFoundError(
                        f"DocumentVersion {resource_version_id} 不存在"
                    )

        elif resource_type == ContextResourceType.REQUIREMENT_VERSION:
            req = uow.requirements.get_by_id(project_id, resource_id)
            if req is None:
                raise ContextResourceNotFoundError(
                    f"Requirement {resource_id} 不存在"
                )
            if resource_version_id is not None:
                versions = uow.requirements.list_versions(project_id, resource_id)
                if not any(v.id == resource_version_id for v in versions):
                    raise ContextResourceNotFoundError(
                        f"RequirementVersion {resource_version_id} 不存在"
                    )

    def _load_document_excerpt(
        self,
        uow: UnitOfWork,
        *,
        document_id: UUID,
        project_id: UUID,
        version_id: UUID | None,
        max_chars: int,
    ) -> str:
        """从 chunk repository 加载文档文本摘要。"""
        if version_id is not None:
            target_version_id = version_id
        else:
            # 获取最新版本
            versions = list(uow.document_versions.list_by_document(project_id, document_id))
            if not versions:
                return "[document has no versions]"
            target_version_id = versions[-1].id

        chunks = list(uow.chunks.list_by_version(target_version_id))
        if not chunks:
            return "[document not yet parsed]"
        text = " ".join(c.text for c in chunks if c.text)
        if len(text) > max_chars:
            text = text[:max_chars] + "..."
        return text

    def _load_requirement_snapshot(
        self,
        uow: UnitOfWork,
        *,
        requirement_id: UUID,
        project_id: UUID,
        version_id: UUID | None,
    ) -> str:
        """加载 RequirementVersion 的 title + description。"""
        versions = list(uow.requirements.list_versions(project_id, requirement_id))
        if not versions:
            return "[requirement has no versions]"
        if version_id is not None:
            matching = [v for v in versions if v.id == version_id]
            if matching:
                target = matching[0]
            else:
                return "[requirement version not found]"
        else:
            target = versions[-1]

        title = getattr(target, "title", "")
        description = getattr(target, "description", "") or ""
        return f"Title: {title}\nDescription: {description}"


def _get_session(uow: UnitOfWork, session_id: UUID) -> BrainstormSession:
    """获取 session 或抛异常。"""
    session = uow.brainstorm_sessions.get_by_id_any(session_id)
    if session is None:
        raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")
    return session
