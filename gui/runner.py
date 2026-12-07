# -*- coding: utf-8 -*-
"""运行 node dist/index.js 子进程，逐行回调日志。

平台差异（node 路径、进程组、杀进程、浏览器缓存位置）全部走 platform_compat，
本文件本身不含任何 os.name 判断。
"""

from __future__ import annotations

import os
import re
import subprocess
import threading
from typing import Callable, Dict, Optional

import platform_compat as pc

# 内置补丁版 Chromium 的修订号，必须与 src/browser/Browser.ts 的 CHROMIUM_REVISION 一致
CHROMIUM_REVISION = '1228'

ANSI_RE = re.compile(r'\x1b\[[0-9;?]*[ -/]*[@-~]')
LEVEL_RE = re.compile(r'\[(ERROR|WARN|WARNING|INFO|DEBUG)\]', re.IGNORECASE)
BALANCE_RE = re.compile(r'currentBalance=(\d+)')
GAIN_RE = re.compile(r'pointsGained=(\d+)')
EMAIL_RE = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub('', text)


def classify(line: str) -> str:
    upper = line.upper()
    level = LEVEL_RE.search(strip_ansi(line))
    if level:
        explicit = level.group(1).upper()
        if explicit == 'ERROR':
            return 'error'
        if explicit in ('WARN', 'WARNING'):
            return 'warn'
    else:
        if ' ERROR' in upper or '失败' in line:
            return 'error'
        if ' WARNING' in upper or '警告' in line:
            return 'warn'
    if '成功' in line or 'COLLECTED' in upper or 'POINTSGAINED' in upper:
        return 'ok'
    return 'info'


class BotRunner:
    """带行回调的子进程包装。"""

    def __init__(self) -> None:
        self.proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self.on_line: Optional[Callable[[str], None]] = None
        self.on_exit: Optional[Callable[[int], None]] = None

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(
        self,
        node_exe: str,
        cwd: str,
        env_overrides: Optional[Dict[str, str]] = None,
        entry: str = 'dist/index.js',
    ) -> None:
        if self.running:
            raise RuntimeError('已有任务在运行')

        # 父进程可能残留 ACCOUNT_* 变量，先清掉，保证 overrides 是唯一来源
        env = {k: v for k, v in os.environ.items() if not k.startswith('ACCOUNT_')}
        env['PYTHONIOENCODING'] = 'utf-8'
        env['NODE_NO_WARNINGS'] = '1'
        # 浏览器缓存固定在用户数据目录，避免写进只读的 app bundle
        bundled = os.path.join(app_root(), 'ms-playwright')
        env['PLAYWRIGHT_BROWSERS_PATH'] = bundled if os.path.isdir(bundled) else os.path.join(pc.data_root(), 'ms-playwright')
        if env_overrides:
            env.update(env_overrides)
        # 后端所有可写文件使用同一个目录，不从只读安装路径推断数据位置。
        env['MRS_DATA_DIR'] = os.path.abspath(cwd)

        self.proc = subprocess.Popen(
            [node_exe, entry],
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding='utf-8',
            errors='replace',
            bufsize=1,
            creationflags=pc.CREATE_NO_WINDOW,
            preexec_fn=pc.child_preexec(),
        )
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        proc = self.proc
        if proc is None or proc.stdout is None:
            return
        try:
            for line in iter(proc.stdout.readline, ''):
                if self.on_line:
                    self.on_line(strip_ansi(line.rstrip('\r\n')))
        except (ValueError, OSError):
            pass
        finally:
            try:
                proc.stdout.close()
            except Exception:  # noqa: BLE001
                pass
        code = proc.wait()
        if self.on_exit:
            self.on_exit(code)

    def stop(self) -> None:
        proc = self.proc
        if proc is None or proc.poll() is not None:
            return
        pc.kill_tree(proc.pid)


def app_root() -> str:
    """项目根（源码运行与打包运行都成立）。"""
    return pc.install_root()


def detect_node() -> str:
    """node 探测顺序：随包 > 工程内 > PATH。"""
    bundled = pc.node_binary()
    if bundled:
        return bundled

    for sub in ('', 'node', 'runtime', os.path.join('runtime', 'node'),
                os.path.join('runtime', 'node', 'bin')):
        candidate = os.path.join(app_root(), sub, pc.NODE_NAME)
        if os.path.isfile(candidate):
            return candidate

    return pc.which('node') or pc.which('node.exe') or ''


def detect_system_chrome() -> str:
    return pc.detect_system_chrome()


def missing_chromium_hint() -> str:
    """缺少内置 Chromium 组件时返回期望的缓存根目录，已装返回空串。"""
    for root in pc.chromium_cache_roots():
        if not os.path.isdir(root):
            continue
        try:
            names = os.listdir(root)
        except OSError:
            continue
        for name in names:
            if name.startswith(f'chromium-{CHROMIUM_REVISION}'):
                return ''
    roots = pc.chromium_cache_roots()
    return roots[0] if roots else ''


def install_chromium_command(node_exe: str) -> list:
    """拼「下载内置 Chromium」的命令，供 GUI 一键补齐组件。"""
    cli = os.path.join(app_root(), 'node_modules', 'patchright', 'cli.js')
    return [node_exe, cli, 'install', 'chromium']
