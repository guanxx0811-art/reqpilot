"""BrainstormSessionService——会话生命周期、项目绑定、归档与恢复。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from uuid import UUID

from reqpilot.application.ports.unit_of_work import UnitOfWork
from reqpilot.domain.brainstorm.entity import BrainstormSession
from reqpilot.domain.enums import BrainstormSessionMode
from reqpilot.domain.errors import (
    NotFoundError,
    SessionNotFoundError,
)


class BrainstormSessionService:
    """AI 需求助手会话 CRUD 服务。"""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def create_session(
        self, *, project_id: UUID | None = None, title: str = ""
    ) -> BrainstormSession:
        """创建临时会话或项目会话。"""
        mode = (
            BrainstormSessionMode.PROJECT_BOUND
            if project_id is not None
            else BrainstormSessionMode.EXPLORATORY
        )
        session = BrainstormSession(project_id=project_id, mode=mode, title=title)

        with self._uow_factory() as uow:
            # 项目会话需验证项目存在
            if project_id is not None:
                project = uow.projects.get_by_id(project_id)
                if project is None or project.is_deleted:
                    raise NotFoundError(f"Project {project_id} 不存在")
            created = uow.brainstorm_sessions.create(session)
            uow.commit()
            return created

    def get_session(self, session_id: UUID, *, project_id: UUID | None = None) -> BrainstormSession:
        """获取单个会话，支持 project isolation。"""
        with self._uow_factory() as uow:
            session = uow.brainstorm_sessions.get_by_id(session_id, project_id=project_id)
            if session is None:
                raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")
            return session

    def list_sessions(self, *, project_id: UUID | None = None) -> Sequence[BrainstormSession]:
        """列出会话——临时会话列表或项目会话列表。"""
        with self._uow_factory() as uow:
            return uow.brainstorm_sessions.list_all(project_id=project_id)

    def update_title(self, session_id: UUID, title: str) -> BrainstormSession:
        """修改会话标题。"""
        with self._uow_factory() as uow:
            session = uow.brainstorm_sessions.get_by_id(session_id)
            if session is None:
                raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")
            session.title = title
            updated = uow.brainstorm_sessions.update(session)
            uow.commit()
            return updated

    def archive_session(self, session_id: UUID) -> BrainstormSession:
        """归档会话。"""
        with self._uow_factory() as uow:
            session = uow.brainstorm_sessions.get_by_id(session_id)
            if session is None:
                raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")
            session.archive()
            updated = uow.brainstorm_sessions.update(session)
            uow.commit()
            return updated

    def restore_session(self, session_id: UUID) -> BrainstormSession:
        """恢复已归档会话。"""
        with self._uow_factory() as uow:
            session = uow.brainstorm_sessions.get_by_id(session_id)
            if session is None:
                raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")
            session.restore()
            updated = uow.brainstorm_sessions.update(session)
            uow.commit()
            return updated

    def delete_session(self, session_id: UUID) -> None:
        """删除会话。"""
        with self._uow_factory() as uow:
            session = uow.brainstorm_sessions.get_by_id(session_id)
            if session is None:
                raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")
            uow.brainstorm_sessions.delete(session_id)
            uow.commit()

    def bind_project(self, session_id: UUID, project_id: UUID) -> BrainstormSession:
        """一次性绑定项目——同时同步该 session 下临时 Story 的项目归属。"""
        with self._uow_factory() as uow:
            # 验证项目存在
            project = uow.projects.get_by_id(project_id)
            if project is None or project.is_deleted:
                raise NotFoundError(f"Project {project_id} 不存在")

            session = uow.brainstorm_sessions.get_by_id_any(session_id)
            if session is None:
                raise SessionNotFoundError(f"BrainstormSession {session_id} 不存在")

            session.bind_project(project_id)
            updated = uow.brainstorm_sessions.update(session)

            # 同步 Story 项目归属
            uow.user_stories.update_project_id(session_id, project_id)

            uow.commit()
            return updated
