# -*- coding: utf-8 -*-
"""跑完任务后关机。

规则（沿用原版定义）：
- 只要跑完就关机，不管成功失败（登录失败 / 风控 / 非 0 退出码一样关）
- 关机前 60 秒倒计时，期间可取消
- 只在「一次完整运行结束」时触发；手动点「停止」不算跑完，不关机

平台实现：
    Windows   shutdown /s /t 60 /d p:0:0，取消用 shutdown /a
              ⚠ 不加 /f —— 加了会强杀未保存文档
    macOS     先在界面上倒计时（Tk after），到时用 osascript 触发系统关机。
              系统层面没有「N 秒后关机」的单条命令可以免费调用（shutdown -h +1
              需要 root），所以倒计时由本程序负责，取消就是撤销定时器。

本文件只放纯逻辑（命令怎么拼、什么情况该关），不碰 tkinter —— 逻辑单独才好自检。
"""

from __future__ import annotations

import subprocess
import sys
from typing import List, Optional

import platform_compat as pc

COUNTDOWN_SECONDS = 60

# Windows 取消命令
_ABORT_CMD: List[str] = ['shutdown', '/a']


# ------------------------------------------------------------------ Windows
def shutdown_command(seconds: int = COUNTDOWN_SECONDS, immediate: bool = False) -> List[str]:
    """拼 Windows shutdown 命令。

    ``/s`` 关机、``/t N`` N 秒后执行、``/d p:0:0`` 标成「其他（计划内）」。
    ⚠ 不加 ``/f``：加了会强杀未保存的文档。
    """
    if immediate:
        return ['shutdown', '/s', '/t', '0', '/d', 'p:0:0']
    safe = max(0, int(seconds))
    return ['shutdown', '/s', '/t', str(safe), '/d', 'p:0:0']


def abort_command() -> List[str]:
    return list(_ABORT_CMD)


def _osascript(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ['osascript', '-e', script],
        capture_output=True, text=True, errors='replace', check=False,
    )


def schedule_shutdown(seconds: int = COUNTDOWN_SECONDS) -> tuple:
    """真正触发关机。返回 (成功?, 错误信息)。

    ⚠ 调用方必须是主线程 —— 这里同步等子进程（命令本身瞬间返回，不阻塞）。
    """
    if pc.IS_WINDOWS:
        try:
            proc = subprocess.run(
                shutdown_command(seconds),
                capture_output=True, text=True, errors='replace',
                creationflags=pc.CREATE_NO_WINDOW, check=False,
            )
        except OSError as exc:
            return (False, f'无法执行 shutdown：{exc}')
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or '').strip() or f'退出码 {proc.returncode}'
            return (False, f'关机命令被拒绝：{detail}')
        return (True, '')

    if pc.IS_MACOS:
        # 路径一：System Events（会在「自动操作」权限里出现一次授权）
        proc = _osascript('tell application "System Events" to shut down')
        if proc.returncode == 0:
            return (True, '')

        # 路径二：loginwindow 的关机事件，无需辅助功能授权
        proc = _osascript('tell application "loginwindow" to «event aevtrsdn»')
        if proc.returncode == 0:
            return (True, '')

        detail = (proc.stderr or '').strip() or f'退出码 {proc.returncode}'
        return (False, f'关机失败：{detail}（系统设置里给本程序授予「辅助功能」权限后重试）')

    try:
        subprocess.run(['systemctl', 'poweroff'], capture_output=True, check=False)
        return (True, '')
    except OSError as exc:
        return (False, f'关机失败：{exc}')


def cancel_shutdown() -> tuple:
    """取消已排定的关机。返回 (成功?, 错误信息)。

    Windows 真的能撤回系统定时器；macOS 的倒计时在 GUI 里，撤回定时器即可，
    系统层没有等待中的关机事件，这里直接返回成功。
    """
    if pc.IS_WINDOWS:
        try:
            proc = subprocess.run(
                abort_command(),
                capture_output=True, text=True, errors='replace',
                creationflags=pc.CREATE_NO_WINDOW, check=False,
            )
        except OSError as exc:
            return (False, f'取消失败：{exc}')
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or '').strip()
            # 1116 = 没有正在进行的关机，视为已取消
            if '1116' in detail or not detail:
                return (True, '')
            return (False, f'取消失败：{detail}')
        return (True, '')

    return (True, '')


def can_schedule() -> bool:
    return pc.IS_WINDOWS or pc.IS_MACOS


# ------------------------------------------------------------------ 配置读写
def load_settings(config: Optional[dict] = None) -> dict:
    """从 config.json 读「跑完关机」设置，缺键默认关闭。"""
    raw = config.get('powerOffAfterRun') if isinstance(config, dict) else None
    if isinstance(raw, bool):
        return {'enabled': raw}
    if not isinstance(raw, dict):
        raw = {}
    return {'enabled': bool(raw.get('enabled', False))}


def apply_settings(config: dict, settings: dict) -> dict:
    """写回 config.json（原地修改并返回）。"""
    config['powerOffAfterRun'] = {'enabled': bool(settings.get('enabled', False))}
    return config


def should_power_off(enabled: bool, exit_code: int, cancelled_by_user: bool) -> bool:
    """判定这次结束要不要关机。

    - 开关没开 → 不关
    - 用户手动点「停止」→ 不关（那是「我喊停」，不是「跑完」）
    - 其余（含非 0 退出码）→ 都关
    """
    if not enabled:
        return False
    if cancelled_by_user:
        return False
    return True


def describe() -> str:
    return (
        f'勾选后，每次任务跑完会自动关机（成功失败都关）；关机前有 {COUNTDOWN_SECONDS} 秒倒计时，'
        '期间可点「取消关机」中止。手动点「停止」不关机。'
    )


if __name__ == '__main__':
    print('平台    :', pc.PLATFORM)
    print('支持关机:', can_schedule())
    if pc.IS_WINDOWS:
        print('关机命令:', ' '.join(shutdown_command()))
        print('取消命令:', ' '.join(abort_command()))
    else:
        print('关机方式: osascript System Events → loginwindow 兜底')
    print('说明    :', describe())
