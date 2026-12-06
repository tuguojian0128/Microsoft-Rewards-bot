# -*- coding: utf-8 -*-
"""系统浏览器进程预检 / 清理（Windows + macOS）。

为什么需要：浏览器的「启动加速 / 后台常驻」会在用户关掉所有窗口后留下后台进程，
占住 user-data-dir 的单例锁。Playwright / Patchright 再启动浏览器时，新实例会把
启动请求转交给它然后自己退出（日志里是「正在现有浏览器会话中打开。」），
CDP 通道建不起来，任务直接失败。

本模块只提供检测与清理能力，**是否结束进程由调用方在弹窗里取得用户明确同意**。
刻意不引入 psutil，避免影响 PyInstaller 打包体积与签名。
"""

from __future__ import annotations

from typing import List, Tuple

import platform_compat as pc

# channel -> 进程名（platform_compat.count_processes 只比对 basename）
_BROWSER_IMAGE = {
    'msedge': 'msedge' if pc.IS_WINDOWS else 'Microsoft Edge',
    'chrome': 'chrome' if pc.IS_WINDOWS else 'Google Chrome',
}

_BROWSER_LABEL = {
    'msedge': 'Microsoft Edge',
    'chrome': 'Google Chrome',
}


def is_supported() -> bool:
    return pc.IS_WINDOWS or pc.IS_MACOS


def image_name(channel: str) -> str:
    return _BROWSER_IMAGE.get(str(channel), '')


def browser_label(channel: str) -> str:
    return _BROWSER_LABEL.get(str(channel), '浏览器')


def count_browser_processes(channel: str = 'msedge') -> int:
    """返回该浏览器的进程数。内置 Chromium（channel=chromium）返回 0。"""
    if not is_supported():
        return 0
    name = image_name(channel)
    if not name:
        return 0
    return pc.count_processes(name)


def kill_browser_processes(channel: str = 'msedge') -> Tuple[bool, str]:
    """结束该浏览器的全部进程。返回 (成功?, 说明)。"""
    if not is_supported():
        return (False, '当前平台不支持进程清理')

    name = image_name(channel)
    if not name:
        return (True, '内置 Chromium 不受此检查影响')

    before = pc.count_processes(name)
    if before == 0:
        return (True, '没有发现运行中的进程')

    ok = pc.kill_processes('msedge' if name == 'msedge' else name)
    after = pc.count_processes(name)
    if after == 0:
        return (True, f'已结束 {before} 个 {browser_label(channel)} 进程')
    if ok:
        return (True, f'已结束 {before - after} 个进程，仍有 {after} 个在运行')
    return (False, f'未能结束 {browser_label(channel)} 进程（可能需要更高权限）')


def preflight(channel: str = 'msedge') -> Tuple[bool, str]:
    """运行前预检：返回 (是否可继续, 给用户看的提示)。

    channel=chromium 时永远可以继续 —— 内置 Chromium 用的是独立 user-data-dir，
    不会被系统浏览器的单例锁影响。
    """
    if channel not in _BROWSER_IMAGE:
        return (True, '')

    count = count_browser_processes(channel)
    if count == 0:
        return (True, '')

    return (
        False,
        f'检测到 {count} 个正在运行的 {browser_label(channel)} 进程。\n\n'
        f'浏览器的后台常驻会占住配置目录，导致自动化浏览器启动失败。\n'
        f'建议结束这些进程后再开始（本程序不会未经确认就关掉它们）。',
    )


def describe(channel: str = 'msedge') -> str:
    """给界面状态行用的一句话。"""
    if not is_supported():
        return '当前平台不做系统浏览器预检'

    if channel not in _BROWSER_IMAGE:
        return '内置 Chromium：使用独立配置目录，不受系统浏览器影响'

    count = count_browser_processes(channel)
    if count == 0:
        return f'{browser_label(channel)}：未发现运行中的进程'
    return f'{browser_label(channel)}：{count} 个进程在运行（建议结束）'


if __name__ == '__main__':
    for ch in ('chromium', 'msedge', 'chrome'):
        print(f'{ch:9s}', describe(ch))
