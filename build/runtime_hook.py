# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 运行时钩子 —— 在 GUI 代码执行之前跑。

只做三件事，都是打包后才会踩到的坑：

1. windowed 模式下 ``sys.stdout`` / ``sys.stderr`` 是 None，
   任何 ``print()`` 都会抛 AttributeError。这里换成 devnull 包装。
2. 统一 UTF-8，避免 Windows 中文日志在 GBK 控制台里报 UnicodeEncodeError。
3. 把随包目录补进 sys.path，让 `import license_keys` 这类
   用户可替换的单文件模块优先命中磁盘上的版本。
"""

import io
import os
import sys


class _NullStream(io.TextIOBase):
    """吞掉所有写入的假 stdout/stderr。"""

    def write(self, _text):  # noqa: D401
        return len(_text) if _text else 0

    def flush(self):
        return None

    def isatty(self):
        return False


if sys.stdout is None:
    sys.stdout = _NullStream()
if sys.stderr is None:
    sys.stderr = _NullStream()

# 环境变量在 Python 初始化后不会重配已打开的流，必须显式设置。
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, 'reconfigure'):
        _stream.reconfigure(encoding='utf-8', errors='replace')

os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
os.environ.setdefault('PYTHONUTF8', '1')

# PyInstaller onefile 会把资源解到 _MEIPASS；onedir 下等于程序目录
_meipass = getattr(sys, '_MEIPASS', '')
if _meipass and _meipass not in sys.path:
    sys.path.insert(0, _meipass)

# macOS 上让 Tk 知道自己在 .app 里，菜单栏与 Dock 名字才正确
if sys.platform == 'darwin':
    os.environ.setdefault('TK_SILENCE_DEPRECATION', '1')
