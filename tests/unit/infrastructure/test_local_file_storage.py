"""LocalFileStorage 单元测试。"""

from __future__ import annotations

import hashlib
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from reqpilot.domain.errors import (
    StorageConflictError,
    StoragePathViolationError,
    StorageWriteFailedError,
    ValidationError,
)
from reqpilot.infrastructure.storage.local_file_storage import (
    LocalFileStorage,
    normalize_pasted_text,
)

ALLOWED = frozenset({"pdf", "docx", "pptx", "xlsx", "txt"})


def _make(tmp_path: Path) -> LocalFileStorage:
    return LocalFileStorage(tmp_path / "storage", ALLOWED, 1_048_576)


def _ids() -> tuple[UUID, UUID, UUID]:
    return uuid4(), uuid4(), uuid4()


def _target(tmp_path: Path, pid: UUID, did: UUID, vid: UUID, ext: str = "txt") -> Path:
    return tmp_path / "storage" / str(pid) / str(did) / str(vid) / f"{vid}.{ext}"


def test_store_file_writes_and_returns_hash(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    pid, did, vid = _ids()
    data = b"%PDF-1.4 hello"
    result = storage.store_file(
        project_id=pid, document_id=did, version_id=vid, ext="pdf", data=data
    )
    assert result.content_hash == hashlib.sha256(data).hexdigest()
    assert result.size_bytes == len(data)
    assert result.relative_path == f"{pid}/{did}/{vid}/{vid}.pdf"
    assert (tmp_path / "storage" / result.relative_path).read_bytes() == data


def test_store_file_idempotent_same_hash(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    pid, did, vid = _ids()
    data = b"abc"
    r1 = storage.store_file(project_id=pid, document_id=did, version_id=vid, ext="txt", data=data)
    r2 = storage.store_file(project_id=pid, document_id=did, version_id=vid, ext="txt", data=data)
    assert r1.content_hash == r2.content_hash
    assert r1.relative_path == r2.relative_path


def test_store_file_conflict_different_hash(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    pid, did, vid = _ids()
    storage.store_file(project_id=pid, document_id=did, version_id=vid, ext="txt", data=b"abc")
    with pytest.raises(StorageConflictError):
        storage.store_file(project_id=pid, document_id=did, version_id=vid, ext="txt", data=b"xyz")


def test_store_file_conflict_keeps_existing(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    pid, did, vid = _ids()
    target = _target(tmp_path, pid, did, vid)
    storage.store_file(project_id=pid, document_id=did, version_id=vid, ext="txt", data=b"abc")
    with pytest.raises(StorageConflictError):
        storage.store_file(project_id=pid, document_id=did, version_id=vid, ext="txt", data=b"xyz")
    # 已存在的不同内容文件保持不变。
    assert target.read_bytes() == b"abc"


def test_store_file_rejects_extension(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    pid, did, vid = _ids()
    with pytest.raises(ValidationError):
        storage.store_file(project_id=pid, document_id=did, version_id=vid, ext="exe", data=b"x")


def test_store_file_rejects_path_segment_in_ext(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    pid, did, vid = _ids()
    for bad in ("pdf/..", "..\\x", "txt/", "/etc"):
        with pytest.raises(ValidationError):
            storage.store_file(project_id=pid, document_id=did, version_id=vid, ext=bad, data=b"x")


def test_store_file_rejects_oversize(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path / "storage", ALLOWED, 4)
    pid, did, vid = _ids()
    with pytest.raises(ValidationError):
        storage.store_file(
            project_id=pid, document_id=did, version_id=vid, ext="txt", data=b"12345"
        )


def test_store_pasted_text_normalizes_bom_and_crlf(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    pid, did, vid = _ids()
    text = "﻿hello\r\nworld\r"
    result = storage.store_pasted_text(project_id=pid, document_id=did, version_id=vid, text=text)
    expected = b"hello\nworld\n"
    assert result.content_hash == hashlib.sha256(expected).hexdigest()
    assert _target(tmp_path, pid, did, vid).read_bytes() == expected
    assert result.relative_path.endswith(f"{vid}.txt")


def test_normalize_pasted_text_keeps_trailing_newline() -> None:
    assert normalize_pasted_text("a\n") == "a\n"
    assert normalize_pasted_text("a") == "a"


def test_store_pasted_text_idempotent(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    pid, did, vid = _ids()
    r1 = storage.store_pasted_text(project_id=pid, document_id=did, version_id=vid, text="hello")
    r2 = storage.store_pasted_text(project_id=pid, document_id=did, version_id=vid, text="hello")
    assert r1.content_hash == r2.content_hash


def test_physical_filename_uses_version_id(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    pid, did, vid = _ids()
    result = storage.store_file(
        project_id=pid, document_id=did, version_id=vid, ext="pdf", data=b"x"
    )
    assert Path(result.relative_path).name == f"{vid}.pdf"
    assert str(pid) not in Path(result.relative_path).name


# ---- 并发不覆盖 ----


def test_concurrent_different_content_no_overwrite(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    pid, did, vid = _ids()
    target = _target(tmp_path, pid, did, vid)
    barrier = threading.Barrier(2)
    results: dict[str, str] = {}

    def write(name: str, data: bytes) -> None:
        barrier.wait()
        try:
            storage.store_file(
                project_id=pid, document_id=did, version_id=vid, ext="txt", data=data
            )
            results[name] = "ok"
        except StorageConflictError:
            results[name] = "conflict"

    with ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(write, "a", b"AAA")
        f2 = ex.submit(write, "b", b"BBB")
        f1.result()
        f2.result()

    assert sorted(results.values()) == ["conflict", "ok"]
    # 最终文件只能是成功者的完整内容。
    final = target.read_bytes()
    assert final in (b"AAA", b"BBB")


def test_concurrent_same_content_idempotent(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    pid, did, vid = _ids()
    target = _target(tmp_path, pid, did, vid)
    barrier = threading.Barrier(2)
    hashes: list[str] = []

    def write() -> None:
        barrier.wait()
        r = storage.store_file(
            project_id=pid, document_id=did, version_id=vid, ext="txt", data=b"same"
        )
        hashes.append(r.content_hash)

    with ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(write)
        f2 = ex.submit(write)
        f1.result()
        f2.result()

    expected = hashlib.sha256(b"same").hexdigest()
    assert len(hashes) == 2
    assert all(h == expected for h in hashes)
    assert target.read_bytes() == b"same"


# ---- 失败路径 ----


def test_mkdir_failure_converted_to_storage_write_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    storage = _make(tmp_path)
    pid, did, vid = _ids()

    def boom(*_args: object, **_kwargs: object) -> None:
        raise OSError("boom")

    monkeypatch.setattr(Path, "mkdir", boom)
    with pytest.raises(StorageWriteFailedError):
        storage.store_file(project_id=pid, document_id=did, version_id=vid, ext="txt", data=b"x")


def test_no_tmp_residue_after_publish_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    storage = _make(tmp_path)
    pid, did, vid = _ids()

    def fail_link(_src: object, _dst: object) -> None:
        raise OSError("link boom")

    monkeypatch.setattr(os, "link", fail_link)
    with pytest.raises(StorageWriteFailedError):
        storage.store_file(project_id=pid, document_id=did, version_id=vid, ext="txt", data=b"x")

    version_dir = tmp_path / "storage" / str(pid) / str(did) / str(vid)
    if version_dir.exists():
        residue = [p for p in version_dir.iterdir() if p.name.endswith(".tmp")]
        assert residue == []


# ---- read_bytes ----


def test_read_bytes_returns_stored_content(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    pid, did, vid = _ids()
    result = storage.store_file(
        project_id=pid, document_id=did, version_id=vid, ext="txt", data=b"hello"
    )
    assert storage.read_bytes(result.relative_path) == b"hello"


def test_read_bytes_rejects_absolute_path(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    with pytest.raises(StoragePathViolationError):
        storage.read_bytes(str(tmp_path / "storage" / "x.txt"))


def test_read_bytes_rejects_traversal(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    with pytest.raises(StoragePathViolationError):
        storage.read_bytes("../secret.txt")


def test_read_bytes_missing_file(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    with pytest.raises(StorageWriteFailedError):
        storage.read_bytes("missing.txt")


def test_read_bytes_error_excludes_absolute_path(tmp_path: Path) -> None:
    storage = _make(tmp_path)
    with pytest.raises(StorageWriteFailedError) as exc:
        storage.read_bytes("missing.txt")
    assert str(tmp_path) not in str(exc.value)
