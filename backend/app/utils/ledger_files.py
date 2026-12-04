"""Exclusive ownership and durable file operations for a managed desktop ledger."""

from collections.abc import Generator
from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
from typing import BinaryIO, TYPE_CHECKING

from app.utils.errors import ApiError

if TYPE_CHECKING:
    from app.utils.app_paths import AppDataPaths


def require_managed_paths(paths: "AppDataPaths", environment: str) -> None:
    if environment not in {"production", "demo"}:
        raise ApiError(400, "Unsupported ledger environment.", "INVALID_ENVIRONMENT")
    demo = environment == "demo"
    root = paths.root / "demo" if demo else paths.root
    db_file = root / "data" / ("smartretail_demo.db" if demo else "smartretail.db")
    expected = (
        (paths.env_root, root),
        (paths.db_file, db_file),
        (paths.data, root / "data"),
        (paths.config, root / "config"),
        (paths.staging, root / "staging"),
        (paths.backups, root / "backups"),
    )
    if any(path != allowed or path.resolve() != allowed for path, allowed in expected):
        raise ApiError(409, "Restore destination is outside the managed ledger.", "INVALID_LEDGER_PATH")


class LedgerOwnership:
    def __init__(self, db_file: Path, handle: BinaryIO) -> None:
        self._db_file = db_file
        self._handle = handle

    def verify(self, db_file: Path) -> None:
        if self._handle.closed or self._db_file != db_file:
            raise ApiError(409, "Exclusive ledger access is unavailable.", "LEDGER_IN_USE")


@contextmanager
def own_ledger(paths: "AppDataPaths", environment: str) -> Generator[LedgerOwnership, None, None]:
    require_managed_paths(paths, environment)
    lock_file = paths.data / "ledger.lock"
    if lock_file.resolve() != lock_file:
        raise ApiError(409, "Ledger lock path is invalid.", "INVALID_LEDGER_PATH")
    with lock_file.open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ApiError(409, "Another process owns the store ledger.", "LEDGER_IN_USE") from exc
        # Closing the handle releases the operating-system lock, including on process exit.
        yield LedgerOwnership(paths.db_file, handle)


def replace_durably(source: Path, destination: Path) -> None:
    """Replace a sibling file atomically and request write-through on Windows."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        move_file = ctypes.WinDLL("kernel32", use_last_error=True).MoveFileExW
        move_file.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD)
        move_file.restype = wintypes.BOOL
        if not move_file(str(source), str(destination), 0x1 | 0x8):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        os.replace(source, destination)
        directory = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def write_durable_json(destination: Path, contents: object) -> None:
    if destination.resolve() != destination:
        raise ApiError(409, "Managed state file path is invalid.", "INVALID_LEDGER_PATH")
    with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".json.tmp", delete=False) as temp:
        staged = Path(temp.name)
        try:
            temp.write(json.dumps(contents, separators=(",", ":")).encode("utf-8"))
            temp.flush()
            os.fsync(temp.fileno())
            temp.close()
            replace_durably(staged, destination)
        finally:
            temp.close()
            staged.unlink(missing_ok=True)
