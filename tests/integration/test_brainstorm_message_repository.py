"""BrainstormMessageRepository 集成测试——真实 PostgreSQL。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from reqpilot.domain.brainstorm.entity import BrainstormMessage, BrainstormSession
from reqpilot.domain.enums import BrainstormMessageRole
from reqpilot.domain.errors import RequestIdPayloadConflictError
from reqpilot.infrastructure.database.repositories.brainstorm_message_repository import (
    SqlAlchemyBrainstormMessageRepository,
)
from reqpilot.infrastructure.database.repositories.brainstorm_session_repository import (
    SqlAlchemyBrainstormSessionRepository,
)


def test_create_and_list_by_session(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    msg_repo = SqlAlchemyBrainstormMessageRepository(db_session)  # type: ignore[arg-type]

    session = session_repo.create(BrainstormSession(title="test"))

    m1 = msg_repo.create(
        BrainstormMessage(
            session_id=session.id,
            role=BrainstormMessageRole.USER,
            content="消息1",
            sequence=0,
            request_id=uuid4(),
        )
    )
    m2 = msg_repo.create(
        BrainstormMessage(
            session_id=session.id,
            role=BrainstormMessageRole.ASSISTANT,
            content="消息2",
            sequence=1,
            request_id=uuid4(),
        )
    )

    messages = msg_repo.list_by_session(session.id)
    assert len(messages) == 2
    assert messages[0].content == "消息1"
    assert messages[1].content == "消息2"
    assert messages[0].sequence == 0
    assert messages[1].sequence == 1


def test_request_id_idempotent_same_fingerprint(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    msg_repo = SqlAlchemyBrainstormMessageRepository(db_session)  # type: ignore[arg-type]

    session = session_repo.create(BrainstormSession(title="test"))
    request_id = uuid4()

    m1 = msg_repo.create(
        BrainstormMessage(
            session_id=session.id,
            role=BrainstormMessageRole.USER,
            content="消息",
            sequence=0,
            request_id=request_id,
            payload_fingerprint="abc123",
        )
    )

    # 相同 request_id + 相同 fingerprint → 返回已有消息（幂等）
    m2 = msg_repo.create(
        BrainstormMessage(
            session_id=session.id,
            role=BrainstormMessageRole.USER,
            content="消息",
            sequence=0,
            request_id=request_id,
            payload_fingerprint="abc123",
        )
    )
    assert m2.id == m1.id
    assert len(msg_repo.list_by_session(session.id)) == 1


def test_request_id_conflict_different_fingerprint(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    msg_repo = SqlAlchemyBrainstormMessageRepository(db_session)  # type: ignore[arg-type]

    session = session_repo.create(BrainstormSession(title="test"))
    request_id = uuid4()

    msg_repo.create(
        BrainstormMessage(
            session_id=session.id,
            role=BrainstormMessageRole.USER,
            content="消息",
            sequence=0,
            request_id=request_id,
            payload_fingerprint="abc123",
        )
    )

    # 相同 request_id + 不同 fingerprint → 冲突
    with pytest.raises(RequestIdPayloadConflictError):
        msg_repo.create(
            BrainstormMessage(
                session_id=session.id,
                role=BrainstormMessageRole.USER,
                content="不同消息",
                sequence=1,
                request_id=request_id,
                payload_fingerprint="xyz789",
            )
        )


def test_sequence_within_session(db_session: object) -> None:
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    msg_repo = SqlAlchemyBrainstormMessageRepository(db_session)  # type: ignore[arg-type]

    session = session_repo.create(BrainstormSession(title="test"))
    # get_next_sequence returns 0 for empty session (COALESCE(MAX(sequence), -1) + 1)
    seq = session_repo.get_next_sequence(session.id)
    assert seq == 0

    msg_repo.create(
        BrainstormMessage(
            session_id=session.id,
            role=BrainstormMessageRole.USER,
            content="msg",
            sequence=0,
            request_id=uuid4(),
        )
    )
    seq = session_repo.get_next_sequence(session.id)
    assert seq == 1
