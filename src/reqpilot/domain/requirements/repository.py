"""Requirement Repository Protocol。"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from reqpilot.domain.requirements.entity import Requirement, RequirementVersion


class RequirementRepository(Protocol):
    """Requirement 与 RequirementVersion 持久化端口。"""

    def create_with_initial_version(
        self,
        requirement: Requirement,
        initial_version: RequirementVersion,
    ) -> tuple[Requirement, RequirementVersion]:
        """原子创建 Requirement 及其首个 RequirementVersion。

        version_number 必须为 1。
        同一事务内完成：插入 Requirement → 插入 Version → 更新 current_version。
        """
        ...

    def get_by_id(self, project_id: UUID, requirement_id: UUID) -> Requirement | None: ...

    def find_by_origin_key(
        self, project_id: UUID, review_run_id: UUID, origin_key: str
    ) -> Requirement | None:
        """按 origin_key 查找，用于 retry 幂等。"""
        ...

    def list_by_project(
        self,
        project_id: UUID,
        limit: int = 50,
        offset: int = 0,
        requirement_type: str | None = None,
        status: str | None = None,
    ) -> list[Requirement]:
        """按 project_id 列表，支持 requirement_type / status 过滤。

        requirement_type 按当前版本过滤；status 按 Requirement 自身状态过滤。
        过滤在分页前执行。
        """
        ...

    def append_version(self, requirement_version: RequirementVersion) -> RequirementVersion:
        """追加新版本。

        1. 锁定 Requirement（SELECT FOR UPDATE）。
        2. 新 version_number = current_version + 1。
        3. 插入完整快照。
        4. 更新 Requirement.current_version。
        5. 同一事务完成。
        并发冲突 fail-closed（UNIQUE 约束 + 行锁）。
        """
        ...

    def get_current_version(
        self, project_id: UUID, requirement_id: UUID
    ) -> RequirementVersion | None: ...

    def list_versions(self, project_id: UUID, requirement_id: UUID) -> list[RequirementVersion]:
        """按 version_number DESC。"""
        ...

    def update(self, requirement: Requirement) -> Requirement:
        """更新 Requirement 的可变字段（status 等）。"""
        ...
