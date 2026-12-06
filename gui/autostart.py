# -*- coding: utf-8 -*-
"""开机自启 —— Windows 走注册表 Run 键，macOS 走 LaunchAgent。

Windows
    写 ``HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run``，
    值名 ``MicrosoftRewardsHelper``。路径含空格必须加引号，否则会被截断。

macOS
    写 ``~/Library/LaunchAgents/cn.hs2049.mrsassistant.plist``，RunAtLoad 触发。
    ProgramArguments 用 ``/usr/bin/open -a <bundle>``，这样由 launchd 拉起时
    仍然走正常的 App 激活流程（图标、Dock、窗口层级都对）；
    单独执行 ``Contents/MacOS/xxx`` 会拿不到正常的 GUI session。

源码运行时（没打包）也能用：Windows 写 ``python.exe gui/app.py``，
macOS 写 ``python3 gui/app.py``，方便开发期验证。
"""

from __future__ import annotations

import os
import plistlib
import subprocess
import sys
from typing import Tuple

import platform_compat as pc

# ---------------------------------------------------------------- Windows
RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
VALUE_NAME = 'MicrosoftRewardsHelper'

# ---------------------------------------------------------------- macOS
LAUNCH_AGENT_ID = 'cn.hs2049.mrsassistant'
LAUNCH_AGENT_PATH = os.path.join(
    os.path.expanduser('~'), 'Library', 'LaunchAgents', f'{LAUNCH_AGENT_ID}.plist'
)


def _winreg():
    """延迟导入 —— 非 Windows 平台 import 会直接失败。"""
    try:
        import winreg
    except ImportError:
        return None
    return winreg


# ------------------------------------------------------------------ 启动命令
def launch_command() -> str:
    """开机时要执行的命令行（Windows 注册表字符串形式）。"""
    if getattr(sys, 'frozen', False):
        exe = os.path.abspath(sys.executable)
    else:
        exe = os.path.abspath(sys.executable)
        script = os.path.join(pc.install_root(), 'gui', 'app.py')
        exe = f'"{exe}" "{script}"'
        return exe

    if ' ' in exe:
        return f'"{exe}"'
    return exe


def launch_argv() -> list:
    """开机时要执行的 argv（macOS plist 用）。"""
    if getattr(sys, 'frozen', False):
        bundle = pc.app_bundle_root()
        if bundle:
            return ['/usr/bin/open', '-a', bundle]
        return [os.path.abspath(sys.executable)]
    return [os.path.abspath(sys.executable), os.path.join(pc.install_root(), 'gui', 'app.py')]


# ------------------------------------------------------------------ 查询
def is_supported() -> bool:
    """当前平台是否支持开机自启。"""
    return pc.IS_WINDOWS or pc.IS_MACOS


def is_enabled() -> bool:
    if pc.IS_WINDOWS:
        winreg = _winreg()
        if winreg is None:
            return False
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
                value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return bool(str(value).strip())
        except OSError:
            return False

    if pc.IS_MACOS:
        if not os.path.isfile(LAUNCH_AGENT_PATH):
            return False
        try:
            with open(LAUNCH_AGENT_PATH, 'rb') as fh:
                data = plistlib.load(fh)
        except Exception:  # noqa: BLE001
            return False
        return bool(data.get('RunAtLoad'))

    return False


def read_entry() -> str:
    """读出当前登记的命令行（用于排障与「路径变了」判断）。"""
    if pc.IS_WINDOWS:
        winreg = _winreg()
        if winreg is None:
            return ''
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
                return str(winreg.QueryValueEx(key, VALUE_NAME)[0])
        except OSError:
            return ''
    if pc.IS_MACOS:
        if not os.path.isfile(LAUNCH_AGENT_PATH):
            return ''
        try:
            with open(LAUNCH_AGENT_PATH, 'rb') as fh:
                data = plistlib.load(fh)
            return ' '.join(data.get('ProgramArguments') or [])
        except Exception:  # noqa: BLE001
            return ''
    return ''


# ------------------------------------------------------------------ 开启
def enable() -> Tuple[bool, str]:
    """登记开机自启。返回 (成功?, 给用户看的原因)。"""
    if pc.IS_WINDOWS:
        winreg = _winreg()
        if winreg is None:
            return (False, '当前系统不支持注册表操作')
        command = launch_command()
        try:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command)
        except OSError as exc:
            return (False, f'写入注册表失败：{exc}')
        return (True, f'已加入开机启动：{command}')

    if pc.IS_MACOS:
        os.makedirs(os.path.dirname(LAUNCH_AGENT_PATH), exist_ok=True)
        payload = {
            'Label': LAUNCH_AGENT_ID,
            'ProgramArguments': launch_argv(),
            'RunAtLoad': True,
            'KeepAlive': False,
            'ProcessType': 'Interactive',
            'LimitLoadToSessionType': 'Aqua',
        }
        try:
            with open(LAUNCH_AGENT_PATH, 'wb') as fh:
                plistlib.dump(payload, fh)
        except OSError as exc:
            return (False, f'写入 LaunchAgent 失败：{exc}')

        # 已登录的会话里立即生效；失败不影响下次登录生效
        subprocess.run(['launchctl', 'unload', LAUNCH_AGENT_PATH],
                       capture_output=True, check=False)
        rc = subprocess.run(['launchctl', 'load', LAUNCH_AGENT_PATH],
                            capture_output=True, text=True, check=False)
        if rc.returncode != 0:
            return (True, '已写入 LaunchAgent，下次登录生效（本次 launchctl load 未成功）')
        return (True, '已加入登录项（LaunchAgent）')

    return (False, '当前平台不支持开机自启')


# ------------------------------------------------------------------ 关闭
def disable() -> Tuple[bool, str]:
    if pc.IS_WINDOWS:
        winreg = _winreg()
        if winreg is None:
            return (False, '当前系统不支持注册表操作')
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, VALUE_NAME)
        except FileNotFoundError:
            return (True, '本来就没开启')
        except OSError as exc:
            return (False, f'删除注册表值失败：{exc}')
        return (True, '已取消开机启动')

    if pc.IS_MACOS:
        if not os.path.isfile(LAUNCH_AGENT_PATH):
            return (True, '本来就没开启')
        subprocess.run(['launchctl', 'unload', LAUNCH_AGENT_PATH],
                       capture_output=True, check=False)
        try:
            os.remove(LAUNCH_AGENT_PATH)
        except OSError as exc:
            return (False, f'删除 LaunchAgent 失败：{exc}')
        return (True, '已取消登录启动')

    return (False, '当前平台不支持开机自启')


def toggle(enabled: bool) -> Tuple[bool, str]:
    return enable() if enabled else disable()


def describe() -> str:
    if pc.IS_WINDOWS:
        return '勾选后，登录 Windows 时自动打开本程序（写入 HKCU\\...\\Run，不需要管理员权限）。'
    if pc.IS_MACOS:
        return '勾选后，登录 macOS 时自动打开本程序（写入 ~/Library/LaunchAgents 下的 plist）。'
    return '当前平台不支持开机自启。'


def status_text() -> str:
    if not is_enabled():
        return '未开启'
    entry = read_entry()
    if not entry:
        return '已开启'
    # 程序被移动过：登记的还是老路径，登录时找不到
    if getattr(sys, 'frozen', False) and os.path.abspath(sys.executable) not in entry:
        return '已开启（路径已失效，建议重新勾选）'
    return '已开启'


if __name__ == '__main__':
    print('平台    :', pc.PLATFORM)
    print('状态    :', status_text())
    print('登记命令:', read_entry() or '(空)')
    print('期望命令:', launch_argv())
