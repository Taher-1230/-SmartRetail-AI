"""Application data directory resolution for Windows desktop, dev, and test modes.

Separates writable files across environments so development, automated testing,
and installed desktop usage never overwrite or mix business directories, and never
write inside Program Files or PyInstaller bundles.
"""

from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class AppDataPaths:
    root: Path
    data: Path
    config: Path
    logs: Path
    backups: Path
    exports: Path
    media: Path
    ml: Path


def resolve_app_data_paths(
    *,
    app_env: str = "development",
    desktop_mode: bool = False,
    explicit_root: str = "",
) -> AppDataPaths:
    """Resolve and create writable application-data subdirectories."""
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

    paths = AppDataPaths(
        root=root,
        data=root / "data",
        config=root / "config",
        logs=root / "logs",
        backups=root / "backups",
        exports=root / "exports",
        media=root / "media",
        ml=root / "ml",
    )
    for folder in (
        paths.root,
        paths.data,
        paths.config,
        paths.logs,
        paths.backups,
        paths.exports,
        paths.media,
        paths.ml,
    ):
        folder.mkdir(parents=True, exist_ok=True)
    return paths
