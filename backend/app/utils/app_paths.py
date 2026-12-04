"""Application data directory resolution for Windows desktop, dev, demo, and test modes.

Separates writable files across environments so development, automated testing,
isolated demo databases, and installed production retail data never mix or overwrite
each other, and never write inside Program Files or PyInstaller bundles.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import getpass
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Literal


EnvironmentMode = Literal["production", "demo"]


@dataclass(frozen=True)
class AppDataPaths:
    root: Path
    env_root: Path
    data: Path
    config: Path
    logs: Path
    backups: Path
    staging: Path
    exports: Path
    media: Path
    ml: Path
    db_file: Path
    db_state_file: Path


def try_restrict_windows_acl(target_path: Path) -> None:
    """Best-effort restriction of sensitive local files/dirs to current Windows user + SYSTEM."""
    if os.name != "nt" or not target_path.exists():
        return
    if "PYTEST_CURRENT_TEST" in os.environ:
        return
    try:
        username = getpass.getuser()
        if not username:
            return
        perm_spec = f"{username}:(OI)(CI)F" if target_path.is_dir() else f"{username}:F"
        sys_spec = "SYSTEM:(OI)(CI)F" if target_path.is_dir() else "SYSTEM:F"
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(
            ["icacls", str(target_path), "/inheritance:r", "/grant:r", perm_spec, "/grant:r", sys_spec],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            creationflags=creationflags,
        )
    except Exception:
        pass


def resolve_app_data_paths(
    *,
    app_env: str = "development",
    desktop_mode: bool = False,
    explicit_root: str = "",
    active_env: str = "production",
) -> AppDataPaths:
    """Resolve and create writable application-data subdirectories for production or demo."""
    cleaned = explicit_root.strip()
    if cleaned:
        root = Path(cleaned).expanduser().resolve()
    else:
        local_app_data = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        base_parent = Path(local_app_data) if local_app_data else (Path.home() / "AppData" / "Local")
        if app_env == "test":
            bucket = "test"
        elif desktop_mode and app_env == "production":
            bucket = "app"
        else:
            bucket = "dev"
        root = (base_parent / "SmartRetail" / bucket).resolve()

    mode: EnvironmentMode = "demo" if active_env.strip().lower() == "demo" else "production"
    env_root = (root / "demo").resolve() if mode == "demo" else root
    db_name = "smartretail_demo.db" if mode == "demo" else "smartretail.db"

    paths = AppDataPaths(
        root=root,
        env_root=env_root,
        data=env_root / "data",
        config=env_root / "config",
        logs=root / "logs",
        backups=env_root / "backups",
        staging=env_root / "staging",
        exports=env_root / "exports",
        media=env_root / "media",
        ml=root / "ml",
        db_file=env_root / "data" / db_name,
        db_state_file=env_root / "config" / "db-state.json",
    )
    for folder in (
        paths.root,
        paths.env_root,
        paths.data,
        paths.config,
        paths.logs,
        paths.backups,
        paths.staging,
        paths.exports,
        paths.media,
        paths.ml,
    ):
        folder.mkdir(parents=True, exist_ok=True)
    return paths


def read_active_desktop_environment(root_config_dir: Path) -> EnvironmentMode:
    """Read persisted active environment ('production' | 'demo') from AppData config."""
    state_file = root_config_dir / "active-env.json"
    try:
        if not state_file.exists():
            return "production"
        parsed = json.loads(state_file.read_text(encoding="utf-8"))
        return "demo" if parsed.get("activeEnvironment") == "demo" else "production"
    except Exception:
        return "production"


def write_active_desktop_environment(root_config_dir: Path, active_env: EnvironmentMode) -> None:
    """Persist active environment atomically without touching business databases."""
    root_config_dir.mkdir(parents=True, exist_ok=True)
    state_file = root_config_dir / "active-env.json"
    tmp_file = root_config_dir / "active-env.json.tmp"
    payload = {
        "activeEnvironment": active_env,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
    }
    tmp_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp_file, state_file)


def read_db_state(paths: AppDataPaths) -> dict[str, object]:
    """Read initialization sentinel (returns neutral defaults if absent)."""
    try:
        if not paths.db_state_file.exists():
            return {"initialized": False}
        data = json.loads(paths.db_state_file.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
        return {"initialized": False, "corruptStateFile": True}
    except Exception:
        return {"initialized": False, "corruptStateFile": True}


def write_db_state(
    paths: AppDataPaths,
    *,
    initialized: bool,
    schema_version: str | None = None,
    db_instance_id: str | None = None,
    mode: str | None = None,
) -> None:
    """Atomically write DB initialization metadata for missing-DB protection."""
    paths.config.mkdir(parents=True, exist_ok=True)
    existing = read_db_state(paths)
    payload = {
        "initialized": bool(initialized),
        "schemaVersion": schema_version if schema_version is not None else existing.get("schemaVersion"),
        "dbInstanceId": db_instance_id if db_instance_id is not None else existing.get("dbInstanceId"),
        "mode": mode if mode is not None else existing.get("mode", "production"),
        "dbPath": str(paths.db_file),
        "updatedAt": datetime.now(timezone.utc).isoformat(),
    }
    tmp_path = paths.config / "db-state.json.tmp"
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp_path, paths.db_state_file)


def check_disk_space_bytes(target_dir: Path, required_bytes: int = 20 * 1024 * 1024) -> tuple[bool, int]:
    """Verify minimum free disk bytes exist before DB init, migration, or backup."""
    probe = target_dir if target_dir.exists() else target_dir.parent
    usage = shutil.disk_usage(probe)
    return usage.free >= required_bytes, usage.free
