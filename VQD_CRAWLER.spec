# -*- mode: python ; coding: utf-8 -*-
#
# VQD_CRAWLER - PyInstaller Build Spec
# Vigipirate Quadcopter Drone - Counter-Surveillance Image Archive
# Author: Miyö Van Stenis
# License: GNU GPL v3
# github.com/Miyitus/VQD_CrawlerV2.0
#
# Supports: Python 3.9 - 3.12 / Windows, macOS, Linux
# Build: python -m PyInstaller VQD_CRAWLER.spec --noconfirm --clean

import sys
import os

block_cipher = None
IS_WINDOWS   = sys.platform == 'win32'
IS_MAC       = sys.platform == 'darwin'

a = Analysis(
    ['VQD_CRAWLER_GUI.py'],
    pathex=['.'],
    binaries=[],
    datas=[
        ('crawler.py',              '.'),
        ('vqd_inspect.py',          '.'),
        ('vqd_gallery.py',          '.'),
        ('VQD_CONFIG_EDITOR.html',  '.'),
        ('sources.json',            '.'),
        ('README.md',               '.'),
        ('VQD_CRAWLER.ico',         '.') if IS_WINDOWS else ('VQD_CRAWLER.ico', '.'),
        ('VQD_CRAWLER_icon.png',    '.'),
    ],
    hiddenimports=[
        'PIL', 'PIL.Image', 'PIL.ImageTk',
        'bs4', 'lxml', 'lxml.etree',
        'icrawler', 'icrawler.builtin', 'icrawler.storage',
        'requests', 'charset_normalizer',
        'tkinter', 'tkinter.ttk', 'tkinter.scrolledtext',
        'tkinter.filedialog', 'tkinter.messagebox',
        'importlib.util', 'logging', 'threading',
        'concurrent.futures', 'json', 'pathlib',
        # used by crawler.py / vqd_gallery.py / vqd_inspect.py, which are
        # loaded from file at run time, so PyInstaller cannot see these imports
        'argparse', 'base64', 'collections', 'csv', 'datetime', 'functools',
        'hashlib', 'html', 'http.server', 'io', 'os', 'random', 're',
        'tempfile', 'time', 'typing', 'urllib.parse', 'webbrowser', 'queue',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['matplotlib', 'numpy', 'scipy', 'pandas', 'jupyter'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='VQD_CRAWLER',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,          # UPX disabled - corrupts DLLs on some systems
    console=False,      # GUI mode - no terminal window
    disable_windowed_traceback=False,
    target_arch=None,   # None = match build machine architecture
    codesign_identity=None,
    entitlements_file=None,
    icon='VQD_CRAWLER.ico' if IS_WINDOWS else (
          'VQD_CRAWLER_icon.png' if IS_MAC else None),
    version_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='VQD_CRAWLER',
)
