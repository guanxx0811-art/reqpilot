"""Edit Lock API request schemas."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EditLockAcquireQuery(BaseModel):
    """POST /edit-lock 请求参数。"""

    model_config = ConfigDict(extra="forbid")

    client_session_id: str = Field(
        min_length=1,
        max_length=128,
        description="客户端会话标识",
    )


class EditLockGetQuery(BaseModel):
    """GET /edit-lock 请求参数。"""

    model_config = ConfigDict(extra="forbid")

    client_session_id: str = Field(
        min_length=1,
        max_length=128,
        description="客户端会话标识",
    )


class EditLockHeartbeatQuery(BaseModel):
    """POST /edit-lock/heartbeat 请求参数。"""

    model_config = ConfigDict(extra="forbid")

    client_session_id: str = Field(
        min_length=1,
        max_length=128,
        description="客户端会话标识",
    )
    lock_token: UUID


class EditLockReleaseQuery(BaseModel):
    """DELETE /edit-lock 请求参数。"""

    model_config = ConfigDict(extra="forbid")

    client_session_id: str = Field(
        min_length=1,
        max_length=128,
        description="客户端会话标识",
    )
    lock_token: UUID
