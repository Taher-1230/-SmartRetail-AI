# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller --onedir specification for SmartRetail compiled Windows backend."""

from pathlib import Path

BACKEND_DIR = Path(SPECPATH).resolve()

hiddenimports = [
    "app.main",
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
]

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
