# -*- coding: utf-8 -*-
"""平台抽象层 —— Windows / macOS 的差异全部收在这一个文件里。

上层（app.py / runner.py / autostart.py / poweroff.py …）只调用本模块，
不再自己判断 os.name、不再直接 import winreg、不再硬编码 %LOCALAPPDATA%。

三个概念分清楚，后面所有路径都由它们派生：

    install_root()   程序本体所在目录（只读，升级会被整体替换）
    data_root()      用户数据目录（.env / config.json / sessions，跨版本保留）
    runtime_root()   随包附带的 node 运行时目录

打包后的布局：

    Windows(onedir)                    macOS(.app)
    ├── MRS助手.exe                    MRS助手.app/Contents/MacOS/MRS助手
    ├── _internal/                     MRS助手.app/Contents/Frameworks/
    ├── runtime/node/node.exe          MRS助手.app/Contents/Resources/app/runtime/node/node
    ├── dist/                          MRS助手.app/Contents/Resources/app/dist/
    └── node_modules/                  MRS助手.app/Contents/Resources/app/node_modules/
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys

# ------------------------------------------------------------------ 平台标识
IS_WINDOWS = sys.platform.startswith('win')
IS_MACOS = sys.platform == 'darwin'
IS_LINUX = sys.platform.startswith('linux')

PLATFORM = 'windows' if IS_WINDOWS else 'macos' if IS_MACOS else 'linux'

# 各平台的进程名（用于查重 / 清理）
NODE_NAME = 'node.exe' if IS_WINDOWS else 'node'
BROWSER_PROCESS = 'msedge' if IS_WINDOWS else ('Microsoft Edge' if IS_MACOS else 'msedge')

# Windows 下所有子进程都要带这个标志，否则 --windowed 打包的 GUI 会闪黑框
CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000) if IS_WINDOWS else 0


# ------------------------------------------------------------------ 路径
def _frozen() -> bool:
    return bool(getattr(sys, 'frozen', False))


def install_root() -> str:
    """程序本体所在目录。

    macOS 的 .app 里 ``sys.executable`` 是 ``.../Contents/MacOS/MRS助手``，
    但随包的 node / dist / node_modules 放在 ``.../Contents/Resources/app``
    —— 放 Resources 才不会破坏 bundle 的签名与 Gatekeeper 校验。
    """
    if _frozen():
        exe = os.path.abspath(sys.executable)
        parent = os.path.dirname(exe)
        # MRS助手.app/Contents/MacOS/MRS助手 -> MRS助手.app/Contents/Resources/app
        if IS_MACOS and os.path.basename(parent) == 'MacOS':
            contents = os.path.dirname(parent)
            if os.path.basename(contents) == 'Contents':
                bundled = os.path.join(contents, 'Resources', 'app')
                if os.path.isdir(bundled):
                    return bundled
        return parent
    # 源码运行：gui/ 的上一级就是工程根
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def app_bundle_root() -> str:
    """macOS 下返回 MRS助手.app 的路径；其它平台返回空串。"""
    if not (IS_MACOS and _frozen()):
        return ''
    exe = os.path.abspath(sys.executable)
    macos_dir = os.path.dirname(exe)
    if os.path.basename(macos_dir) == 'MacOS':
        return os.path.dirname(os.path.dirname(macos_dir))
    return ''


APP_DIR_NAME = 'MRS助手'


def data_root() -> str:
    """用户数据目录（不保证已存在）。

    优先级：MRS_DATA_DIR 环境变量 > 平台标准位置。
    GUI 与 node 后端必须算出同一个值，否则会读写两份 .env。
    """
    override = os.environ.get('MRS_DATA_DIR', '').strip()
    if override:
        return os.path.abspath(os.path.expanduser(override))

    if IS_WINDOWS:
        base = os.environ.get('LOCALAPPDATA', '').strip()
        if not base:
            base = os.path.join(os.path.expanduser('~'), 'AppData', 'Local')
        return os.path.join(base, APP_DIR_NAME)

    if IS_MACOS:
        return os.path.join(os.path.expanduser('~'), 'Library', 'Application Support', APP_DIR_NAME)

    base = os.environ.get('XDG_DATA_HOME', '').strip() or os.path.join(
        os.path.expanduser('~'), '.local', 'share'
    )
    return os.path.join(base, APP_DIR_NAME)


def ensure_data_root() -> str:
    root = data_root()
    os.makedirs(root, exist_ok=True)
    if IS_MACOS:
        # 别让 iCloud / Spotlight 把 sessions/*.sqlite 同步走
        _exclude_from_backup(root)
    return root


def _exclude_from_backup(path: str) -> None:
    """给数据目录打上「不参与 iCloud/Time Machine 备份」标记，失败无所谓。"""
    try:
        subprocess.run(
            ['xattr', '-wx', 'com.apple.metadata:com_apple_backup_excludeItem',
             'com.apple.backupd', path],
            capture_output=True, timeout=3, check=False,
        )
    except Exception:  # noqa: BLE001
        pass


def runtime_root() -> str:
    """随包 node 运行时的目录（找不到返回 install_root）。"""
    root = install_root()
    for sub in ('runtime/node', 'runtime', 'node', ''):
        candidate = os.path.join(root, sub) if sub else root
        if os.path.isfile(os.path.join(candidate, NODE_NAME)):
            return candidate
    return root


def node_binary() -> str:
    """随包 node 的绝对路径；没有则返回空串。"""
    candidate = os.path.join(runtime_root(), NODE_NAME)
    return candidate if os.path.isfile(candidate) else ''


def chromium_cache_roots() -> list:
    """Playwright / Patchright 浏览器缓存的候选根目录（按优先级）。

    node 后端读的是 PLAYWRIGHT_BROWSERS_PATH，未设置时按平台默认位置找。
    打包版把缓存放在数据目录下，避免落进只读的 app bundle。
    """
    roots = []
    override = os.environ.get('PLAYWRIGHT_BROWSERS_PATH', '').strip()
    if override and override != '0':
        roots.append(override)
    roots.append(os.path.join(install_root(), 'ms-playwright'))
    roots.append(os.path.join(data_root(), 'ms-playwright'))

    if IS_WINDOWS:
        local = os.environ.get('LOCALAPPDATA', '') or os.path.join(
            os.path.expanduser('~'), 'AppData', 'Local'
        )
        roots.append(os.path.join(local, 'ms-playwright'))
        roots.append(os.path.join(local, 'patchright'))
    elif IS_MACOS:
        roots.append(os.path.join(os.path.expanduser('~'), 'Library', 'Caches', 'ms-playwright'))
        roots.append(os.path.join(os.path.expanduser('~'), 'Library', 'Caches', 'patchright'))
    else:
        roots.append(os.path.join(os.path.expanduser('~'), '.cache', 'ms-playwright'))

    # patchright 自带一份下载缓存时也认
    roots.append(os.path.join(install_root(), 'node_modules', 'patchright-core', '.local-browsers'))
    seen = set()
    out = []
    for r in roots:
        r = os.path.abspath(os.path.expanduser(r))
        if r not in seen:
            seen.add(r)
            out.append(r)
    return out


# ------------------------------------------------------------------ 字体
_shared_fonts_loaded = False


def load_ui_fonts() -> bool:
    """只为本进程注册随包字体，使两端中文排版使用相同字形与度量。"""
    global _shared_fonts_loaded
    if _shared_fonts_loaded:
        return True
    import ctypes
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.dirname(__file__)))
    paths = [os.path.join(base, 'assets', 'fonts', 'MRSSansSC-' + weight + '.ttf')
             for weight in ('Regular', 'Bold')]
    if not all(os.path.isfile(path) for path in paths):
        return False
    try:
        if IS_WINDOWS:
            add = ctypes.windll.gdi32.AddFontResourceExW
            add.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
            _shared_fonts_loaded = all(add(path, 0x10, None) > 0 for path in paths)
        elif IS_MACOS:
            cf = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
            ct = ctypes.CDLL('/System/Library/Frameworks/CoreText.framework/CoreText')
            cf.CFURLCreateFromFileSystemRepresentation.argtypes = [
                ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_bool]
            cf.CFURLCreateFromFileSystemRepresentation.restype = ctypes.c_void_p
            cf.CFRelease.argtypes = [ctypes.c_void_p]
            ct.CTFontManagerRegisterFontsForURL.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p]
            ct.CTFontManagerRegisterFontsForURL.restype = ctypes.c_bool
            loaded = []
            for path in paths:
                raw = os.fsencode(path)
                url = cf.CFURLCreateFromFileSystemRepresentation(None, raw, len(raw), False)
                try:
                    loaded.append(bool(ct.CTFontManagerRegisterFontsForURL(url, 1, None)))
                finally:
                    cf.CFRelease(url)
            _shared_fonts_loaded = all(loaded)
    except (OSError, AttributeError):
        return False
    return _shared_fonts_loaded


def ui_font_family() -> str:
    if _shared_fonts_loaded:
        return 'MRS Sans SC'
    return 'Microsoft YaHei UI' if IS_WINDOWS else 'PingFang SC'


def mono_font_family() -> str:
    return 'Consolas' if IS_WINDOWS else 'Menlo'


def apply_dpi_awareness() -> None:
    """Windows 高分屏别糊；macOS 由系统 Retina 处理，无需干预。"""
    if not IS_WINDOWS:
        return
    try:
        from ctypes import windll

        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------ 文件 / 进程
def open_in_file_manager(path: str) -> None:
    """在系统文件管理器里打开目录（失败抛异常，由调用方提示）。"""
    if IS_WINDOWS:
        os.startfile(path)  # noqa: S606
    elif IS_MACOS:
        subprocess.Popen(['open', path])
    else:
        subprocess.Popen(['xdg-open', path])


def reveal_file(path: str) -> None:
    """在文件管理器里选中某个文件。"""
    if IS_WINDOWS:
        subprocess.Popen(['explorer', '/select,', os.path.normpath(path)])
    elif IS_MACOS:
        subprocess.Popen(['open', '-R', path])
    else:
        subprocess.Popen(['xdg-open', os.path.dirname(path)])


def kill_tree(pid: int) -> None:
    """连同子进程一起结束（node 会拉 chromium，只杀父进程会留一堆僵尸）。

    Windows 用 taskkill /T /F；POSIX 先对整个进程组发 TERM，宽限 3 秒再 KILL。
    """
    if IS_WINDOWS:
        subprocess.run(
            ['taskkill', '/PID', str(pid), '/T', '/F'],
            capture_output=True, creationflags=CREATE_NO_WINDOW, check=False,
        )
        return

    try:
        pgid = os.getpgid(pid)
    except OSError:
        pgid = None

    try:
        if pgid is not None:
            os.killpg(pgid, signal.SIGTERM)
        else:
            os.kill(pid, signal.SIGTERM)
    except OSError:
        return

    import time

    for _ in range(30):
        try:
            os.kill(pid, 0)
        except OSError:
            return
        time.sleep(0.1)

    try:
        if pgid is not None:
            os.killpg(pgid, signal.SIGKILL)
        else:
            os.kill(pid, signal.SIGKILL)
    except OSError:
        pass


def child_preexec():
    """POSIX 下让子进程自成进程组，便于 killpg 一次收干净。"""
    if IS_WINDOWS:
        return None

    def _setsid() -> None:
        try:
            os.setsid()
        except OSError:
            pass

    return _setsid


def count_processes(image_name: str) -> int:
    """按进程名数实例个数（不区分大小写，只匹配 basename）。

    image_name 传 'msedge' / 'Microsoft Edge' / 'chrome' 都可以。
    """
    needle = image_name.lower()
    try:
        if IS_WINDOWS:
            out = subprocess.run(
                ['tasklist', '/FO', 'CSV', '/NH'],
                capture_output=True, text=True, errors='replace',
                creationflags=CREATE_NO_WINDOW, timeout=10, check=False,
            ).stdout
            total = 0
            for line in out.splitlines():
                first = line.split('","')[0].strip('" ').lower()
                if first.startswith(needle):
                    total += 1
            return total

        out = subprocess.run(
            ['ps', '-Ao', 'comm='],
            capture_output=True, text=True, errors='replace', timeout=10, check=False,
        ).stdout
        total = 0
        for line in out.splitlines():
            base = os.path.basename(line.strip())
            if base.lower().startswith(needle):
                total += 1
        return total
    except Exception:  # noqa: BLE001
        return 0


def kill_processes(image_name: str) -> bool:
    """按名字结束进程，成功返回 True。"""
    try:
        if IS_WINDOWS:
            rc = subprocess.run(
                ['taskkill', '/IM', f'{image_name}.exe', '/F', '/T'],
                capture_output=True, creationflags=CREATE_NO_WINDOW, check=False,
            ).returncode
            return rc == 0
        if IS_MACOS:
            rc = subprocess.run(
                ['pkill', '-f', f'/{image_name}'], capture_output=True, check=False
            ).returncode
            return rc == 0
        rc = subprocess.run(['pkill', '-f', image_name], capture_output=True, check=False).returncode
        return rc == 0
    except Exception:  # noqa: BLE001
        return False


def detect_system_chrome() -> str:
    """已安装的系统 Chrome 路径，没有返回空串。"""
    if IS_WINDOWS:
        try:
            import winreg
        except ImportError:
            winreg = None
        if winreg is not None:
            key_path = r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe'
            for hive, view in (
                (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
                (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY),
                (winreg.HKEY_CURRENT_USER, 0),
            ):
                try:
                    with winreg.OpenKey(hive, key_path, 0, winreg.KEY_READ | view) as key:
                        value = str(winreg.QueryValueEx(key, '')[0]).strip().strip('"')
                    if value and os.path.isfile(value):
                        return value
                except OSError:
                    continue
        for base in (
            os.environ.get('ProgramFiles', r'C:\Program Files'),
            os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'),
            os.environ.get('LOCALAPPDATA', ''),
        ):
            if base:
                candidate = os.path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe')
                if os.path.isfile(candidate):
                    return candidate
        return ''

    candidates = (
        '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
        os.path.expanduser('~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),
        '/usr/bin/google-chrome',
        '/usr/bin/chromium',
        '/snap/bin/chromium',
    )
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return ''


def detect_system_edge() -> str:
    """已安装的系统 Edge 路径，没有返回空串。"""
    if IS_WINDOWS:
        for base in (
            os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'),
            os.environ.get('ProgramFiles', r'C:\Program Files'),
            os.environ.get('LOCALAPPDATA', ''),
        ):
            if base:
                candidate = os.path.join(base, 'Microsoft', 'Edge', 'Application', 'msedge.exe')
                if os.path.isfile(candidate):
                    return candidate
        return ''

    candidates = (
        '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
        os.path.expanduser('~/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'),
    )
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return ''


def which(name: str) -> str:
    return shutil.which(name) or ''


def describe() -> str:
    """诊断用的一行摘要。"""
    return (
        f'platform={PLATFORM} arch={os.uname().machine if hasattr(os, "uname") else "?"} '
        f'install={install_root()} data={data_root()} node={node_binary() or "(PATH)"}'
    )


if __name__ == '__main__':
    print('平台     :', PLATFORM)
    print('工程根   :', install_root())
    print('数据目录 :', data_root())
    print('node     :', node_binary() or '未随包，走 PATH: ' + (which('node') or '无'))
    print('Chrome   :', detect_system_chrome() or '未安装')
    print('Edge     :', detect_system_edge() or '未安装')
    print('浏览器缓存:')
    for p in chromium_cache_roots():
        print('   ', p, '(存在)' if os.path.isdir(p) else '')
