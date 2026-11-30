# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building the standalone BibSort executable (Windows, macOS, Linux).

Build locally with:
    pyinstaller --clean --noconfirm bibsort.spec
"""

import sys

block_cipher = None

a = Analysis(
    ["app.py"],
    pathex=["."],
    binaries=[],
    datas=[
        ("static", "static"),
    ],
    hiddenimports=[
        "aiohttp",
        "database",
        "database.core",
        "database.catalog",
        "database.playlists",
        "database.insights",
        "database.schema",
        "database.utils",
        "clients",
        "clients.spotify",
        "clients.musicbrainz",
        "clients.discogs",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "pytest",
        "unittest",
        "tkinter",
        "_pytest",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="BibSort",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
