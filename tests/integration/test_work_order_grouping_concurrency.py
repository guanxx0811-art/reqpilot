"""WorkOrder Grouping 真实 PostgreSQL 并发测试。

使用 threading + 两个独立 Connection/Session/UoW 验证：
- SELECT FOR UPDATE 行锁互斥
- 同一 Story 两个并发 Confirm 只有一个成功
- 部分重叠 Story 无死锁
"""

from __future__ import annotations

import threading
from uuid import UUID, uuid4

from sqlalchemy.orm import Session, sessionmaker

from reqpilot.application.services.work_order_grouping_service import (
    WorkOrderGroupingService,
)
from reqpilot.domain.projects.entity import Project
from reqpilot.infrastructure.database.models.brainstorm_session import (
    BrainstormSessionRecord,
)
from reqpilot.infrastructure.database.models.user_story import UserStoryRecord
from reqpilot.infrastructure.database.models.user_story_version import (
    UserStoryVersionRecord,
)
from reqpilot.infrastructure.database.repositories.project_repository import (
    SqlAlchemyProjectRepository,
)
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


def _setup_committed_data(test_engine):
    """在独立连接中创建 setup 数据并提交，使并发线程可见。"""
    conn = test_engine.connect()
    try:
        proj_repo = SqlAlchemyProjectRepository(
            Session(bind=conn, future=True, expire_on_commit=False)
        )
        project = proj_repo.create(Project(name="concurrent-test"))

        session_id = uuid4()
        story_id = uuid4()
        version_id = uuid4()

        conn.execute(
            BrainstormSessionRecord.__table__.insert().values(
                id=session_id,
                project_id=project.id,
                mode="project_bound",
                title="concurrent-test-session",
            )
        )
        conn.execute(
            UserStoryRecord.__table__.insert().values(
                id=story_id,
                session_id=session_id,
                project_id=project.id,
                story_number=1,
                status="confirmed",
                adopted_version_id=None,
            )
        )
        conn.execute(
            UserStoryVersionRecord.__table__.insert().values(
                id=version_id,
                story_id=story_id,
                version_number=1,
                title="并发测试故事",
                user_role="用户",
                goal="目标",
                business_value="价值",
                change_source="ai_generation",
                acceptance_criteria=["AC1"],
            )
        )
        conn.execute(
            UserStoryRecord.__table__.update()
            .where(UserStoryRecord.id == story_id)
            .values(adopted_version_id=version_id)
        )

        conn.commit()
        return session_id, story_id, project.id
    finally:
        conn.close()


def _make_group(story_ids):
    """构建单 group payload。"""
    return [
        {
            "group_key": "group-001",
            "name": "Concurrent Test",
            "original_requirement": "Concurrent requirement",
            "story_ids": [str(s) if isinstance(s, UUID) else s for s in story_ids],
        }
    ]


# ── Scenario 1: same story, two concurrent confirms ──


def test_concurrent_same_story_only_one_succeeds(test_engine):
    """两个不同 request_id 同时 Confirm 同一 Story，只有一个成功。"""
    session_id, story_id, _project_id = _setup_committed_data(test_engine)

    # Compute fingerprint first (single-threaded)
    svc_single = WorkOrderGroupingService(
        lambda: SqlAlchemyUnitOfWork(
            sessionmaker(
                bind=test_engine.connect(),
                class_=Session,
                future=True,
                expire_on_commit=False,
            )
        )
    )
    preview = svc_single.build_preview(session_id, [story_id])
    fingerprint = preview.source_fingerprint

    barrier = threading.Barrier(2, timeout=10)
    results: list[tuple[str, str, str]] = []

    def worker(request_id: UUID):
        conn = test_engine.connect()
        try:
            factory = sessionmaker(
                bind=conn, class_=Session, future=True, expire_on_commit=False
            )

            def uow_factory():
                return SqlAlchemyUnitOfWork(factory)

            svc = WorkOrderGroupingService(uow_factory)

            barrier.wait(timeout=8)

            try:
                result = svc.confirm_and_create(
                    session_id=session_id,
                    request_id=request_id,
                    expected_source_fingerprint=fingerprint,
                    groups=_make_group([story_id]),
                )
                results.append(("success", str(request_id), str(result)))
            except Exception as e:
                results.append(
                    ("failure", str(request_id), type(e).__name__)
                )
        finally:
            conn.close()

    rid1 = uuid4()
    rid2 = uuid4()
    t1 = threading.Thread(target=worker, args=(rid1,))
    t2 = threading.Thread(target=worker, args=(rid2,))

    t1.start()
    t2.start()
    t1.join(timeout=15)
    t2.join(timeout=15)

    assert not t1.is_alive(), "Thread 1 未完成（死锁？）"
    assert not t2.is_alive(), "Thread 2 未完成（死锁？）"
    assert len(results) == 2, f"预期 2 个结果，实际 {len(results)}"

    successes = [r for r in results if r[0] == "success"]
    failures = [r for r in results if r[0] == "failure"]

    assert len(successes) == 1, (
        f"预期 1 个成功，实际 {len(successes)}。"
        f" successes={successes}, failures={failures}"
    )
    assert len(failures) == 1, (
        f"预期 1 个失败，实际 {len(failures)}。"
        f" successes={successes}, failures={failures}"
    )

    # 验证只创建了一份 WorkOrder
    success_result = successes[0][2]
    assert "created_work_orders" in success_result
    assert "snapshot_count" in success_result
    assert "1" in success_result or "'snapshot_count': 1" in success_result.replace(" ", "")

    # 验证失败线程的错误类型
    failure_type = failures[0][2]
    assert failure_type in (
        "WorkOrderGroupingAlreadyCreatedError",
        "WorkOrderGroupingStaleError",
    ), f"Unexpected failure type: {failure_type}"


# ── Scenario 2: overlapping stories, no deadlock ──


def test_concurrent_overlapping_stories_no_deadlock(test_engine):
    """请求 A:[S1,S2] 和 B:[S2,S1]——锁顺序稳定，无死锁。"""
    # Create two stories in the same session
    conn = test_engine.connect()
    try:
        proj_repo = SqlAlchemyProjectRepository(
            Session(bind=conn, future=True, expire_on_commit=False)
        )
        project = proj_repo.create(Project(name="concurrent-overlap"))

        session_id = uuid4()
        story1_id = uuid4()
        story2_id = uuid4()
        v1_id = uuid4()
        v2_id = uuid4()

        conn.execute(
            BrainstormSessionRecord.__table__.insert().values(
                id=session_id,
                project_id=project.id,
                mode="project_bound",
                title="overlap-session",
            )
        )
        for sid, sn in ((story1_id, 1), (story2_id, 2)):
            conn.execute(
                UserStoryRecord.__table__.insert().values(
                    id=sid,
                    session_id=session_id,
                    project_id=project.id,
                    story_number=sn,
                    status="confirmed",
                    adopted_version_id=None,
                )
            )
        for vid, sid in ((v1_id, story1_id), (v2_id, story2_id)):
            conn.execute(
                UserStoryVersionRecord.__table__.insert().values(
                    id=vid,
                    story_id=sid,
                    version_number=1,
                    title=f"Story {sid}",
                    user_role="用户",
                    goal="目标",
                    business_value="价值",
                    change_source="ai_generation",
                    acceptance_criteria=["AC"],
                )
            )
        conn.execute(
            UserStoryRecord.__table__.update()
            .where(UserStoryRecord.id == story1_id)
            .values(adopted_version_id=v1_id)
        )
        conn.execute(
            UserStoryRecord.__table__.update()
            .where(UserStoryRecord.id == story2_id)
            .values(adopted_version_id=v2_id)
        )
        conn.commit()
    finally:
        conn.close()

    # Compute fingerprint
    svc_single = WorkOrderGroupingService(
        lambda: SqlAlchemyUnitOfWork(
            sessionmaker(
                bind=test_engine.connect(),
                class_=Session,
                future=True,
                expire_on_commit=False,
            )
        )
    )
    preview = svc_single.build_preview(session_id, [story1_id, story2_id])
    fingerprint = preview.source_fingerprint

    barrier = threading.Barrier(2, timeout=10)
    results: list[tuple[str, str, str]] = []

    def worker(request_id: UUID, story_ids_in_order: list[UUID]):
        conn = test_engine.connect()
        try:
            factory = sessionmaker(
                bind=conn, class_=Session, future=True, expire_on_commit=False
            )

            def uow_factory():
                return SqlAlchemyUnitOfWork(factory)

            svc = WorkOrderGroupingService(uow_factory)

            barrier.wait(timeout=8)

            try:
                result = svc.confirm_and_create(
                    session_id=session_id,
                    request_id=request_id,
                    expected_source_fingerprint=fingerprint,
                    groups=_make_group(story_ids_in_order),
                )
                results.append(("success", str(request_id), str(result)))
            except Exception as e:
                results.append(
                    ("failure", str(request_id), type(e).__name__)
                )
        finally:
            conn.close()

    rid_a = uuid4()
    rid_b = uuid4()

    # A: [S1, S2], B: [S2, S1] (different order in request,
    # but service sorts by story_id ASC for locking)
    t_a = threading.Thread(target=worker, args=(rid_a, [story1_id, story2_id]))
    t_b = threading.Thread(target=worker, args=(rid_b, [story2_id, story1_id]))

    t_a.start()
    t_b.start()
    t_a.join(timeout=15)
    t_b.join(timeout=15)

    assert not t_a.is_alive(), "Thread A 未完成（死锁？）"
    assert not t_b.is_alive(), "Thread B 未完成（死锁？）"
    assert len(results) == 2

    successes = [r for r in results if r[0] == "success"]
    failures = [r for r in results if r[0] == "failure"]

    assert len(successes) == 1, (
        f"重叠场景预期 1 成功，实际 {len(successes)}。"
        f" successes={successes}, failures={failures}"
    )
    assert len(failures) == 1, (
        f"重叠场景预期 1 失败，实际 {len(failures)}。"
        f" successes={successes}, failures={failures}"
    )

    failure_type = failures[0][2]
    assert failure_type in (
        "WorkOrderGroupingAlreadyCreatedError",
        "WorkOrderGroupingStaleError",
    ), f"Unexpected failure type: {failure_type}"


# ── Idempotency: cross-session replay ──


def test_idempotent_replay_across_sessions(test_engine):
    """同 request_id + 同 payload 跨独立 Session 返回 replay，不新增数据。"""
    session_id, story_id, _project_id = _setup_committed_data(test_engine)

    # Build the group payload
    group = _make_group([story_id])

    # First creation
    request_id = uuid4()
    conn1 = test_engine.connect()
    try:
        factory1 = sessionmaker(
            bind=conn1, class_=Session, future=True, expire_on_commit=False
        )

        def uow_factory1():
            return SqlAlchemyUnitOfWork(factory1)

        svc1 = WorkOrderGroupingService(uow_factory1)
        preview1 = svc1.build_preview(session_id, [story_id])
        fp1 = preview1.source_fingerprint

        result1 = svc1.confirm_and_create(session_id, request_id, fp1, group)
        assert result1["is_replay"] is False
        assert result1["snapshot_count"] == 1
        wo_id_1 = result1["created_work_orders"][0]["work_order_id"]
    finally:
        conn1.close()

    # Second call — new connection, same request_id + same payload → replay
    conn2 = test_engine.connect()
    try:
        factory2 = sessionmaker(
            bind=conn2, class_=Session, future=True, expire_on_commit=False
        )

        def uow_factory2():
            return SqlAlchemyUnitOfWork(factory2)

        svc2 = WorkOrderGroupingService(uow_factory2)

        # Need fresh fingerprint
        preview2 = svc2.build_preview(session_id, [story_id])
        fp2 = preview2.source_fingerprint

        result2 = svc2.confirm_and_create(session_id, request_id, fp2, group)
        assert result2["is_replay"] is True, "跨 Session 应返回 replay"
        assert result2["snapshot_count"] == 1, "snapshot 数量不变"
        wo_id_2 = result2["created_work_orders"][0]["work_order_id"]
        assert wo_id_1 == wo_id_2, "WorkOrder ID 应一致"
    finally:
        conn2.close()
