# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 构建配置 —— Windows(onedir) 与 macOS(.app) 共用。

这个 spec 只打 Python GUI 层。node 后端（dist/、node_modules/）和 node 运行时
（runtime/node/）不经过 PyInstaller —— 它们由 build_macos.sh / build_windows.ps1
在打包后拷进产物目录，原因：

  1. node_modules 动辄几万个文件，塞进 PyInstaller 会让分析阶段慢到不可用
  2. 浏览器二进制和原生模块（impit）必须按平台各自 npm install，不能跨平台复用
  3. 用户要能单独升级 node 后端而不重装 GUI

产物布局见 gui/platform_compat.py 的模块注释。
"""

import os
import sys

from PyInstaller.utils.hooks import collect_data_files

SPEC_DIR = os.path.abspath(SPECPATH)
ROOT = os.path.abspath(os.path.join(SPEC_DIR, '..'))
GUI = os.path.join(ROOT, 'gui')
ASSETS = os.path.join(ROOT, 'assets')

APP_NAME = 'Microsoft Rewards 助手'
APP_VERSION = '2026.12.6.3'
BUNDLE_ID = 'cn.hs2049.mrsassistant'

# 随包的数据文件（相对 ROOT 的路径 -> 包内目标目录）
datas = [
    (os.path.join(ROOT, 'config.example.json'), '.'),
    (os.path.join(ASSETS, 'fonts'), 'assets/fonts'),
]
# customtkinter 的主题 json / 字体资源必须显式收集，否则打包后界面起不来
datas += collect_data_files('customtkinter')

# license_keys 用 try/except 导入，静态分析可能漏掉
hiddenimports = [
    'license_keys',
    'tkinter',
    'tkinter.filedialog',
    'tkinter.messagebox',
]

# 图标：有就用，没有就让 PyInstaller 用默认图标
if sys.platform == 'darwin':
    _icon = os.path.join(ASSETS, 'icon.icns')
else:
    _icon = os.path.join(ASSETS, 'icon.ico')
icon_path = _icon if os.path.isfile(_icon) else None

a = Analysis(
    [os.path.join(GUI, 'app.py')],
    pathex=[GUI],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[os.path.join(SPEC_DIR, 'runtime_hook.py')],
    excludes=[
        'pytest', 'unittest', 'pydoc', 'doctest',
        'numpy', 'pandas', 'matplotlib', 'scipy',
        'PyQt5', 'PyQt6', 'PySide2', 'PySide6',
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)

if sys.platform == 'darwin':
    app = BUNDLE(
        coll,
        name=f'{APP_NAME}.app',
        icon=icon_path,
        bundle_identifier=BUNDLE_ID,
        version=APP_VERSION,
        info_plist={
            'CFBundleName': APP_NAME,
            'CFBundleDisplayName': APP_NAME,
            'CFBundleIdentifier': BUNDLE_ID,
            'CFBundleShortVersionString': APP_VERSION,
            'CFBundleVersion': APP_VERSION,
            'NSHighResolutionCapable': True,
            'LSMinimumSystemVersion': '11.0',
            # 常规前台应用：需要 Dock 图标和菜单栏
            'LSUIElement': False,
            'NSRequiresAquaSystemAppearance': False,
            # 提示用户本程序会启动浏览器与网络请求
            'NSHumanReadableCopyright': 'GPL-3.0-or-later',
        },
    )
