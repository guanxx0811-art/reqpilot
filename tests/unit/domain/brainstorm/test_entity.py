"""Brainstorm 领域实体单元测试。"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from reqpilot.domain.brainstorm.entity import BrainstormMessage, BrainstormSession
from reqpilot.domain.enums import (
    BrainstormMessageRole,
    BrainstormSessionMode,
    BrainstormSessionStatus,
)
from reqpilot.domain.errors import SessionAlreadyBoundError


class TestBrainstormSessionCreation:
    """BrainstormSession 创建规则。"""

    def test_create_exploratory_session(self) -> None:
        session = BrainstormSession()
        assert session.project_id is None
        assert session.mode == BrainstormSessionMode.EXPLORATORY
        assert session.status == BrainstormSessionStatus.ACTIVE
        assert session.title == ""
        assert isinstance(session.id, UUID)

    def test_create_project_bound_session(self) -> None:
        project_id = uuid4()
        session = BrainstormSession(
            project_id=project_id,
            mode=BrainstormSessionMode.PROJECT_BOUND,
        )
        assert session.project_id == project_id
        assert session.mode == BrainstormSessionMode.PROJECT_BOUND

    def test_project_bound_requires_project_id(self) -> None:
        with pytest.raises(ValueError, match="PROJECT_BOUND"):
            BrainstormSession(mode=BrainstormSessionMode.PROJECT_BOUND, project_id=None)

    def test_exploratory_requires_no_project_id(self) -> None:
        with pytest.raises(ValueError, match="EXPLORATORY"):
            BrainstormSession(
                mode=BrainstormSessionMode.EXPLORATORY, project_id=uuid4()
            )

    def test_title_stripped(self) -> None:
        session = BrainstormSession(title="  你好  ")
        assert session.title == "你好"

    def test_title_blank_becomes_empty(self) -> None:
        session = BrainstormSession(title="   ")
        assert session.title == ""

    def test_title_max_300_chars(self) -> None:
        session = BrainstormSession(title="a" * 300)
        assert len(session.title) == 300

    def test_title_over_300_raises(self) -> None:
        with pytest.raises(ValueError, match="title"):
            BrainstormSession(title="a" * 301)

    def test_default_title_empty_string(self) -> None:
        session = BrainstormSession()
        assert session.title == ""


class TestBrainstormSessionBindProject:
    """一次性项目绑定。"""

    def test_bind_exploratory_to_project(self) -> None:
        session = BrainstormSession()
        project_id = uuid4()
        session.bind_project(project_id)
        assert session.project_id == project_id
        assert session.mode == BrainstormSessionMode.PROJECT_BOUND

    def test_bind_already_bound_raises(self) -> None:
        project_id = uuid4()
        session = BrainstormSession(
            project_id=project_id,
            mode=BrainstormSessionMode.PROJECT_BOUND,
        )
        with pytest.raises(SessionAlreadyBoundError):
            session.bind_project(uuid4())

    def test_bind_non_uuid_raises(self) -> None:
        session = BrainstormSession()
        with pytest.raises(ValueError, match="UUID"):
            session.bind_project("not-a-uuid")  # type: ignore[arg-type]


class TestBrainstormSessionArchiveRestore:
    """归档和恢复。"""

    def test_archive_active_session(self) -> None:
        session = BrainstormSession()
        session.archive()
        assert session.status == BrainstormSessionStatus.ARCHIVED

    def test_restore_archived_session(self) -> None:
        session = BrainstormSession()
        session.archive()
        session.restore()
        assert session.status == BrainstormSessionStatus.ACTIVE

    def test_archive_already_archived_raises(self) -> None:
        session = BrainstormSession()
        session.archive()
        with pytest.raises(ValueError, match="不可归档"):
            session.archive()

    def test_restore_active_raises(self) -> None:
        session = BrainstormSession()
        with pytest.raises(ValueError, match="不可恢复"):
            session.restore()


class TestBrainstormMessage:
    """BrainstormMessage 校验规则。"""

    def test_create_valid_message(self) -> None:
        msg = BrainstormMessage(
            session_id=uuid4(),
            role=BrainstormMessageRole.USER,
            content="测试消息",
            sequence=0,
            request_id=uuid4(),
        )
        assert msg.role == BrainstormMessageRole.USER
        assert msg.content == "测试消息"
        assert msg.sequence == 0

    def test_empty_content_raises(self) -> None:
        with pytest.raises(ValueError, match="content"):
            BrainstormMessage(
                session_id=uuid4(),
                role=BrainstormMessageRole.USER,
                content="   ",
                sequence=0,
                request_id=uuid4(),
            )

    def test_negative_sequence_raises(self) -> None:
        with pytest.raises(ValueError, match="sequence"):
            BrainstormMessage(
                session_id=uuid4(),
                role=BrainstormMessageRole.USER,
                content="test",
                sequence=-1,
                request_id=uuid4(),
            )

    def test_payload_fingerprint_max_64(self) -> None:
        msg = BrainstormMessage(
            session_id=uuid4(),
            role=BrainstormMessageRole.USER,
            content="test",
            sequence=0,
            request_id=uuid4(),
            payload_fingerprint="a" * 64,
        )
        assert len(msg.payload_fingerprint) == 64

    def test_payload_fingerprint_over_64_raises(self) -> None:
        with pytest.raises(ValueError, match="payload_fingerprint"):
            BrainstormMessage(
                session_id=uuid4(),
                role=BrainstormMessageRole.USER,
                content="test",
                sequence=0,
                request_id=uuid4(),
                payload_fingerprint="a" * 65,
            )
