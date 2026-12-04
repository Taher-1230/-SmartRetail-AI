# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller --onedir specification for SmartRetail compiled Windows backend."""

from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

BACKEND_DIR = Path(SPECPATH).resolve()

hiddenimports = [
    "sqlite3",
    "_sqlite3",
    "app.main",
    "app.utils.money",
    "app.utils.rate_limit",
    "app.services.sqlite_bootstrap",
    "app.services.setup_service",
    "app.services.backup_service",
    "app.services.demo_seeder",
    "app.routers.system",
    "app.routers.setup",
    "app.routers.backups",
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.http.httptools_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "psycopg",
    "psycopg_binary",
    "argon2",
    "_cffi_backend",
    "openpyxl",
    "email_validator",
    "pydantic_settings",
    "alembic",
]

datas = [
    (str(BACKEND_DIR / "alembic.ini"), "."),
    (str(BACKEND_DIR / "alembic"), "alembic"),
] + collect_data_files("tzdata")

excludes = [
    "pytest",
    "_pytest",
    "tkinter",
    "unittest",
]

a = Analysis(
    [str(BACKEND_DIR / "desktop_entry.py")],
    pathex=[str(BACKEND_DIR)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="smartretail-backend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="smartretail-backend",
)
