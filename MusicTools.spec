# -*- mode: python ; coding: utf-8 -*-
import os
import sys

# Ensure the local venv site-packages is on the search path
_venv = os.path.join(os.path.dirname(os.path.abspath(SPECPATH)), '.venv-windows')
_site_packages = os.path.join(_venv, 'Lib', 'site-packages')

a = Analysis(
    ['gui.py'],
    pathex=[_site_packages],
    binaries=[],
    datas=[
        ('src', 'src'),
    ],
    hiddenimports=[
        'src.collector',
        'src.filesystem',
        'src.ffmpeg',
        'src.tagger',
        'mutagen',
        'mutagen.flac',
        'tqdm',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='MusicTools',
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
