"""Requirement Repository 集成测试。"""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

import pytest

from reqpilot.domain.enums import RequirementType
from reqpilot.domain.errors import ConflictError
from reqpilot.domain.projects.entity import Project
from reqpilot.domain.requirements.entity import Requirement, RequirementVersion
from reqpilot.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


def _seed_project(uow: SqlAlchemyUnitOfWork) -> Project:
    p = Project(name="test-project")
    uow.projects.create(p)
    uow.commit()
    return p


class TestCreateWithInitialVersion:
    def test_atomic_create(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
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
            result_req, result_rv = uow.requirements.create_with_initial_version(
                req, rv
            )
            uow.commit()
            assert result_req.id == req.id
            assert result_req.current_version == 1
            assert result_rv.version_number == 1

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

    def test_origin_key_duplicate(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
        with uow_factory() as uow:
            p = _seed_project(uow)
            # 创建 ReviewRun 以获得 non-NULL created_by_review_run_id
            from reqpilot.domain.reviews.entity import ReviewRun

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
            )
            uow.requirements.create_with_initial_version(req1, rv1)
            uow.commit()

            req2 = Requirement(
                project_id=p.id,
                origin_key="REQ-DUP",
                created_by_review_run_id=run_id,
            )
            rv2 = RequirementVersion(
                project_id=p.id,
                requirement_id=req2.id,
                version_number=1,
                title="T2",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            with pytest.raises(ConflictError):
                uow.requirements.create_with_initial_version(req2, rv2)


class TestRequirementAppendVersion:
    def test_append_version(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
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

            updated_req = uow.requirements.get_by_id(p.id, req.id)
            assert updated_req is not None
            assert updated_req.current_version == 2

    def test_get_current_version(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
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

            current = uow.requirements.get_current_version(p.id, req.id)
            assert current is not None
            assert current.version_number == 1

            rv2 = RequirementVersion(
                project_id=p.id,
                requirement_id=req.id,
                version_number=2,
                title="V2",
                requirement_type=RequirementType.FUNCTIONAL,
            )
            uow.requirements.append_version(rv2)
            uow.commit()

            current2 = uow.requirements.get_current_version(p.id, req.id)
            assert current2 is not None
            assert current2.version_number == 2

    def test_list_versions(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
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
            uow.requirements.append_version(rv2)
            uow.commit()

            versions = uow.requirements.list_versions(p.id, req.id)
            assert len(versions) == 2
            assert versions[0].version_number == 2
            assert versions[1].version_number == 1

    def test_project_isolation(
        self, uow_factory: Callable[[], SqlAlchemyUnitOfWork]
    ) -> None:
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
