"""UnitOfWork Port：短事务边界与 Repository 聚合。

Application 通过 UnitOfWork 访问 Repository，事务提交由 UnitOfWork 负责，
Repository 自身不得 commit/rollback。
"""

from __future__ import annotations

from types import TracebackType
from typing import Protocol

from reqpilot.application.ports.chunk_repository import ChunkRepository
from reqpilot.domain.document_versions.repository import DocumentVersionRepository


class UnitOfWork(Protocol):
    """短事务工作单元。"""

    @property
    def document_versions(self) -> DocumentVersionRepository: ...

    @property
    def chunks(self) -> ChunkRepository: ...

    def __enter__(self) -> UnitOfWork: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...
