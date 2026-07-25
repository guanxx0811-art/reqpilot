"""领域异常，供 Application 与 API 层转换。"""

from __future__ import annotations


class DomainError(Exception):
    """领域错误基类。"""


class NotFoundError(DomainError):
    """资源不存在或跨项目访问。"""


class ConflictError(DomainError):
    """资源冲突，如版本号重复。"""


class ValidationError(DomainError):
    """业务校验失败。"""
