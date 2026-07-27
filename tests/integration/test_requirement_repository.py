"""Requirement Repository 集成测试。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from reqpilot.domain.enums import RequirementType
from reqpilot.domain.errors import ConflictError
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.requirements.entity import Requirement, RequirementVersion
from reqpilot.domain.reviews.entity import ReviewRun
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


def _seed_project(uow: SqlAlchemyUnitOfWork) -> Project:
    p = Project(name="test-project")
    uow.projects.create(p)
    uow.commit()
    return p


class TestCreateWithInitialVersion:
    def test_atomic_create(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            req = Requirement(project_id=p.id, origin_key="REQ-001")
            rv = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=1,
                title="用户登录",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            result_req, result_rv = uow.requirements.create_with_initial_version(req, rv)
            uow.commit()
            assert result_req.id == req.id
            assert result_req.current_version == 1

    def test_version_number_not_1_raises(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            req = Requirement(project_id=p.id, origin_key="REQ-001")
            rv = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=2,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            with pytest.raises(ValueError, match="必须为 1"):
                uow.requirements.create_with_initial_version(req, rv)

    def test_project_id_mismatch(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            req = Requirement(project_id=p.id, origin_key="REQ-001")
            rv = RequirementVersion(
                project_id=uuid4(),
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            with pytest.raises(ValueError, match="project_id.*不一致"):
                uow.requirements.create_with_initial_version(req, rv)

    def test_requirement_id_mismatch(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            req = Requirement(project_id=p.id, origin_key="REQ-001")
            rv = RequirementVersion(
                project_id=p.id,
                requirement_id=uuid4(),
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            with pytest.raises(ValueError, match="requirement_id.*不一致"):
                uow.requirements.create_with_initial_version(req, rv)

    def test_review_run_id_mismatch_non_null(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            req = Requirement(
                project_id=p.id, origin_key="REQ-001", created_by_review_run_id=run.id
            )
            rv = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
                review_run_id=uuid4(),  # 不一致
            )
            with pytest.raises(ValueError, match="review_run_id"):
                uow.requirements.create_with_initial_version(req, rv)

    def test_review_run_id_mismatch_null_vs_non_null(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            req = Requirement(
                project_id=p.id, origin_key="REQ-001"
            )  # created_by_review_run_id=None
            rv = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
                review_run_id=run.id,  # 非空，但 req 为空
            )
            with pytest.raises(ValueError, match="为空时"):
                uow.requirements.create_with_initial_version(req, rv)

    def test_origin_key_duplicate_same_run(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            run_id = run.id
            req1 = Requirement(
                project_id=p.id, origin_key="REQ-DUP", created_by_review_run_id=run_id
            )
            rv1 = RequirementVersion(
                project_id=p.id,
                requirement_id=req1.id,
                version_number=1,
                title="T1",
                requirement_type=RequirementType.FUNCTIONAL,
                review_run_id=run_id,
            )
            uow.requirements.create_with_initial_version(req1, rv1)
            uow.commit()
            req2 = Requirement(
                project_id=p.id, origin_key="REQ-DUP", created_by_review_run_id=run_id
            )
            rv2 = RequirementVersion(
                project_id=p.id,
                requirement_id=req2.id,
                version_number=1,
                title="T2",
                requirement_type=RequirementType.FUNCTIONAL,
                review_run_id=run_id,
            )
            with pytest.raises(ConflictError):
                uow.requirements.create_with_initial_version(req2, rv2)

    def test_origin_key_different_run_allowed(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            run1 = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            run2 = uow.review_runs.create(ReviewRun(project_id=p.id), [])
            uow.commit()
            req1 = Requirement(
                project_id=p.id, origin_key="REQ-DIFF", created_by_review_run_id=run1.id
            )
            rv1 = RequirementVersion(
                project_id=p.id,
                requirement_id=req1.id,
                version_number=1,
                title="T1",
                requirement_type=RequirementType.FUNCTIONAL,
                review_run_id=run1.id,
            )
            uow.requirements.create_with_initial_version(req1, rv1)
            uow.commit()
            req2 = Requirement(
                project_id=p.id, origin_key="REQ-DIFF", created_by_review_run_id=run2.id
            )
            rv2 = RequirementVersion(
                project_id=p.id,
                requirement_id=req2.id,
                version_number=1,
                title="T2",
                requirement_type=RequirementType.FUNCTIONAL,
                review_run_id=run2.id,
            )
            result_req, _ = uow.requirements.create_with_initial_version(req2, rv2)
            uow.commit()
            assert result_req.id != req1.id

    def test_origin_key_null_run_id_duplicate(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            req1 = Requirement(project_id=p.id, origin_key="REQ-NULL")
            rv1 = RequirementVersion(
                project_id=p.id,
                requirement_id=req1.id,
                version_number=1,
                title="T1",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            uow.requirements.create_with_initial_version(req1, rv1)
            uow.commit()
            req2 = Requirement(project_id=p.id, origin_key="REQ-NULL")
            rv2 = RequirementVersion(
                project_id=p.id,
                requirement_id=req2.id,
                version_number=1,
                title="T2",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            with pytest.raises(ConflictError):
                uow.requirements.create_with_initial_version(req2, rv2)

    def test_find_by_origin_key_none_run_id(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            req = Requirement(project_id=p.id, origin_key="REQ-NULL-FIND")
            rv = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            uow.requirements.create_with_initial_version(req, rv)
            uow.commit()
            found = uow.requirements.find_by_origin_key(p.id, None, "REQ-NULL-FIND")
            assert found is not None
            assert found.id == req.id


class TestRequirementAppendVersion:
    def test_append_and_list(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            req = Requirement(project_id=p.id, origin_key="REQ-001")
            rv1 = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=1,
                title="V1",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            uow.requirements.create_with_initial_version(req, rv1)
            uow.commit()
            rv2 = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=2,
                title="V2",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            appended = uow.requirements.append_version(rv2)
            uow.commit()
            assert appended.version_number == 2
            updated = uow.requirements.get_by_id(p.id, req.id)
            assert updated is not None
            assert updated.current_version == 2

    def test_project_isolation(self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]) -> None:
        with uow_factory() as uow:
            p1 = Project(name="p1")
            p2 = Project(name="p2")
            uow.projects.create(p1)
            uow.projects.create(p2)
            uow.commit()
            req = Requirement(project_id=p1.id, origin_key="REQ-001")
            rv = RequirementVersion(
                project_id=p1.id,
                requirement_id=req.id,
                version_number=1,
                title="T",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            uow.requirements.create_with_initial_version(req, rv)
            uow.commit()
            assert uow.requirements.get_by_id(p2.id, req.id) is None

    def test_concurrent_append_version(self, db_connection, db_session) -> None:
        """两个独立 Session 竞争 append 相同 next version：只有一个成功。"""
        from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork

        factory = sessionmaker(
            bind=db_connection,
            class_=Session,
            future=True,
            join_transaction_mode="create_savepoint",
        )
        with SqlAlchemyUnitOfWork(factory) as uow:
            p = Project(name="p")
            uow.projects.create(p)
            uow.commit()
            req = Requirement(project_id=p.id, origin_key="REQ-CONC")
            rv1 = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=1,
                title="V1",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            uow.requirements.create_with_initial_version(req, rv1)
            uow.commit()
            pid, rid = p.id, req.id

        factory1 = sessionmaker(
            bind=db_connection,
            class_=Session,
            future=True,
            join_transaction_mode="create_savepoint",
        )
        factory2 = sessionmaker(
            bind=db_connection,
            class_=Session,
            future=True,
            join_transaction_mode="create_savepoint",
        )

        uow1 = SqlAlchemyUnitOfWork(factory1)
        uow2 = SqlAlchemyUnitOfWork(factory2)
        error_raised = False
        with uow1, uow2:
            rv_a = RequirementVersion(
                project_id=pid,
                requirement_id=rid,
                version_number=2,
                title="V2a",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            rv_b = RequirementVersion(
                project_id=pid,
                requirement_id=rid,
                version_number=2,
                title="V2b",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            uow1.requirements.append_version(rv_a)
            uow1.commit()
            try:
                uow2.requirements.append_version(rv_b)
                uow2.commit()
            except ConflictError:
                error_raised = True

        assert error_raised
        factory3 = sessionmaker(
            bind=db_connection,
            class_=Session,
            future=True,
            join_transaction_mode="create_savepoint",
        )
        with SqlAlchemyUnitOfWork(factory3) as verify:
            updated = verify.requirements.get_by_id(pid, rid)
            assert updated is not None
            assert updated.current_version == 2
            versions = verify.requirements.list_versions(pid, rid)
            assert len(versions) == 2
