"""RequirementRepository SQLAlchemy 实现。"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from reqpilot.domain.enums import RequirementStatus, RequirementType, RiskLevel
from reqpilot.domain.errors import ConflictError, NotFoundError
from reqpilot.domain.requirements.entity import Requirement, RequirementVersion
from reqpilot.infrastructure.database.models.requirement import RequirementRecord
from reqpilot.infrastructure.database.models.requirement_version import RequirementVersionRecord

_ORIGIN_KEY_UNIQUE_CONSTRAINT = "requirements_origin_key_unique"
_VERSION_NUMBER_UNIQUE_CONSTRAINT = "requirement_versions_requirement_version_unique"


class SqlAlchemyRequirementRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create_with_initial_version(
        self,
        requirement: Requirement,
        initial_version: RequirementVersion,
    ) -> tuple[Requirement, RequirementVersion]:
        if initial_version.version_number != 1:
            raise ValueError("initial_version.version_number 必须为 1")

        # 1. 插入 Requirement
        req_record = RequirementRecord(
            id=requirement.id,
            project_id=requirement.project_id,
            created_by_review_run_id=requirement.created_by_review_run_id,
            origin_key=requirement.origin_key,
            status=requirement.status.value,
            current_version=1,
        )
        self._session.add(req_record)
        try:
            self._session.flush()
        except IntegrityError as exc:
            if _constraint_name(exc) == _ORIGIN_KEY_UNIQUE_CONSTRAINT:
                raise ConflictError("origin_key 冲突") from exc
            raise

        # 2. 插入首个版本
        ver_record = _version_to_record(initial_version)
        self._session.add(ver_record)
        self._session.flush()

        return (
            _requirement_to_entity(req_record),
            _version_to_entity(ver_record),
        )

    def get_by_id(self, project_id: UUID, requirement_id: UUID) -> Requirement | None:
        stmt = select(RequirementRecord).where(
            RequirementRecord.project_id == project_id,
            RequirementRecord.id == requirement_id,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _requirement_to_entity(record) if record else None

    def find_by_origin_key(
        self, project_id: UUID, review_run_id: UUID, origin_key: str
    ) -> Requirement | None:
        stmt = select(RequirementRecord).where(
            RequirementRecord.project_id == project_id,
            RequirementRecord.created_by_review_run_id == review_run_id,
            RequirementRecord.origin_key == origin_key,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _requirement_to_entity(record) if record else None

    def list_by_project(
        self, project_id: UUID, limit: int = 50, offset: int = 0
    ) -> list[Requirement]:
        stmt = (
            select(RequirementRecord)
            .where(RequirementRecord.project_id == project_id)
            .limit(limit)
            .offset(offset)
        )
        records = self._session.execute(stmt).scalars().all()
        return [_requirement_to_entity(r) for r in records]

    def append_version(self, requirement_version: RequirementVersion) -> RequirementVersion:
        # 1. 锁定 Requirement
        req_record = self._get_requirement_for_update(
            requirement_version.project_id, requirement_version.requirement_id
        )

        # 2. 校验 version_number
        expected = req_record.current_version + 1
        if requirement_version.version_number != expected:
            raise ConflictError(
                f"version_number 必须为 {expected}，实际: {requirement_version.version_number}"
            )

        # 3. 插入完整快照
        ver_record = _version_to_record(requirement_version)
        self._session.add(ver_record)
        try:
            self._session.flush()
        except IntegrityError as exc:
            if _constraint_name(exc) == _VERSION_NUMBER_UNIQUE_CONSTRAINT:
                raise ConflictError("version_number 冲突") from exc
            raise

        # 4. 更新 current_version
        req_record.current_version = requirement_version.version_number
        self._session.flush()

        return _version_to_entity(ver_record)

    def get_current_version(
        self, project_id: UUID, requirement_id: UUID
    ) -> RequirementVersion | None:
        req = self._session.execute(
            select(RequirementRecord).where(
                RequirementRecord.project_id == project_id,
                RequirementRecord.id == requirement_id,
            )
        ).scalar_one_or_none()
        if req is None:
            return None
        stmt = select(RequirementVersionRecord).where(
            RequirementVersionRecord.project_id == project_id,
            RequirementVersionRecord.requirement_id == requirement_id,
            RequirementVersionRecord.version_number == req.current_version,
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        return _version_to_entity(record) if record else None

    def list_versions(self, project_id: UUID, requirement_id: UUID) -> list[RequirementVersion]:
        stmt = (
            select(RequirementVersionRecord)
            .where(
                RequirementVersionRecord.project_id == project_id,
                RequirementVersionRecord.requirement_id == requirement_id,
            )
            .order_by(RequirementVersionRecord.version_number.desc())
        )
        records = self._session.execute(stmt).scalars().all()
        return [_version_to_entity(r) for r in records]

    def _get_requirement_for_update(
        self, project_id: UUID, requirement_id: UUID
    ) -> RequirementRecord:
        stmt = (
            select(RequirementRecord)
            .where(
                RequirementRecord.project_id == project_id,
                RequirementRecord.id == requirement_id,
            )
            .with_for_update()
        )
        record = self._session.execute(stmt).scalar_one_or_none()
        if record is None:
            raise NotFoundError(f"Requirement {requirement_id} 不存在")
        return record


def _requirement_to_entity(record: RequirementRecord) -> Requirement:
    return Requirement(
        id=record.id,
        project_id=record.project_id,
        created_by_review_run_id=record.created_by_review_run_id,
        origin_key=record.origin_key,
        status=RequirementStatus(record.status),
        current_version=record.current_version,
        created_at=record.created_at,
        updated_at=record.updated_at,
        deleted_at=record.deleted_at,
    )


def _version_to_entity(record: RequirementVersionRecord) -> RequirementVersion:
    br = record.business_rules
    ac = record.acceptance_criteria
    return RequirementVersion(
        id=record.id,
        project_id=record.project_id,
        requirement_id=record.requirement_id,
        review_run_id=record.review_run_id,
        version_number=record.version_number,
        title=record.title,
        description=record.description,
        requirement_type=RequirementType(record.requirement_type),
        user_role=record.user_role,
        scenario=record.scenario,
        expected_behavior=record.expected_behavior,
        business_rules=tuple(br) if br else (),
        acceptance_criteria=tuple(ac) if ac else (),
        risk_level=RiskLevel(record.risk_level),
        confidence=record.confidence,
        created_at=record.created_at,
    )


def _version_to_record(v: RequirementVersion) -> RequirementVersionRecord:
    br = list(v.business_rules) if v.business_rules else None
    ac = list(v.acceptance_criteria) if v.acceptance_criteria else None
    return RequirementVersionRecord(
        id=v.id,
        project_id=v.project_id,
        requirement_id=v.requirement_id,
        review_run_id=v.review_run_id,
        version_number=v.version_number,
        title=v.title,
        description=v.description,
        requirement_type=v.requirement_type.value,
        user_role=v.user_role,
        scenario=v.scenario,
        expected_behavior=v.expected_behavior,
        business_rules=br,
        acceptance_criteria=ac,
        risk_level=v.risk_level.value,
        confidence=v.confidence,
    )


def _constraint_name(exc: IntegrityError) -> str | None:
    diag = getattr(exc.orig, "diag", None)
    if diag is None:
        return None
    name = getattr(diag, "constraint_name", None)
    if isinstance(name, str):
        return name
    return None
