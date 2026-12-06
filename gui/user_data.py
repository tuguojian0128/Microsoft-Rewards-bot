# -*- coding: utf-8 -*-
"""用户数据目录 —— 换版本不丢账号。

默认位置（platform_compat.data_root()）：

    Windows  %LOCALAPPDATA%\\MRS助手\\
    macOS    ~/Library/Application Support/MRS助手/

为什么不在安装目录：用户升级是「下新包 → 解压 → 旧目录删掉」，
.env / config.json / sessions 跟着安装目录走的话，每次换版本都要重输账号密码。

目录内容：
    .env               账号（邮箱、密码、TOTP 密钥、代理）
    config.json        行为配置
    clawbot-auth.json  ClawBot 登录态
    sessions/          登录 Cookie / 指纹（免密登录凭证）

读取优先级（GUI 与 node 后端必须一致，否则两边读写不同文件）：
    1. MRS_DATA_DIR 环境变量
    2. platform_compat.data_root()
    3. 安装目录（老用户升级前的旧位置，找到就复制过来）

迁移策略：复制，不移动 —— 旧文件留在安装目录，用户想回退还能直接跑。
"""

from __future__ import annotations

import os
import shutil
from typing import List, Tuple

import platform_compat as pc

APP_DIR_NAME = pc.APP_DIR_NAME

DATA_FILES: List[str] = ['.env', 'config.json', 'clawbot-auth.json']
DATA_DIRS: List[str] = ['sessions']


def app_root() -> str:
    """安装目录（exe / .app 所在位置，源码运行时是工程根）。"""
    return pc.install_root()


def data_root() -> str:
    """用户数据目录的绝对路径（不保证已存在）。"""
    return pc.data_root()


def ensure_data_root() -> str:
    """创建数据目录并返回路径。"""
    root = pc.ensure_data_root()
    for name in DATA_DIRS:
        os.makedirs(os.path.join(root, name), exist_ok=True)
    return root


# ------------------------------------------------------------------ 复制工具
def _copy_missing(src: str, dst: str) -> bool:
    """把 src 里缺的条目复制到 dst，已存在的不覆盖。返回是否真的复制了。"""
    copied = False
    try:
        if os.path.isdir(src):
            os.makedirs(dst, exist_ok=True)
            for name in os.listdir(src):
                s = os.path.join(src, name)
                d = os.path.join(dst, name)
                if os.path.exists(d):
                    continue
                if os.path.isdir(s):
                    shutil.copytree(s, d, dirs_exist_ok=True)
                else:
                    shutil.copy2(s, d)
                copied = True
        else:
            parent = os.path.dirname(dst)
            if parent:
                os.makedirs(parent, exist_ok=True)
            shutil.copy2(src, dst)
            copied = True
    except OSError:
        return copied
    return copied


def _replace(src: str, dst: str) -> bool:
    """用 src 覆盖 dst（目录先清空）。失败不抛，保持旧数据可用。"""
    try:
        if os.path.isdir(dst):
            shutil.rmtree(dst, ignore_errors=True)
        elif os.path.exists(dst):
            os.remove(dst)
    except OSError:
        pass
    return _copy_missing(src, dst)


def _dir_mtime(path: str) -> float:
    """目录里最新的文件时间（只看一层，够判断 sessions 是否更新过）。"""
    newest = 0.0
    try:
        for name in os.listdir(path):
            full = os.path.join(path, name)
            try:
                newest = max(newest, os.path.getmtime(full))
            except OSError:
                continue
    except OSError:
        pass
    return newest


def _mtime(path: str) -> float:
    try:
        return _dir_mtime(path) if os.path.isdir(path) else os.path.getmtime(path)
    except OSError:
        return 0.0


def _snapshot(path: str) -> Tuple[bool, float]:
    """(是否存在, 最新修改时间) —— 用来判断 resolve() 有没有真的动过它。"""
    if not os.path.exists(path):
        return (False, 0.0)
    return (True, _mtime(path))


# ------------------------------------------------------------------ 路径解析
def resolve(name: str) -> str:
    """某项数据文件实际该用的路径。

    规则：
      * 安装目录没有 → 用用户数据目录那份
      * 安装目录有、用户目录没有 → 复制过来
      * 两边都有 → 比较修改时间，安装目录那份更新就覆盖用户目录
        （用户习惯把新版 .env 拷进安装目录，那份必须生效）

    返回的永远是用户数据目录的路径，往后读写都落在那儿。
    """
    if name not in DATA_FILES and name not in DATA_DIRS:
        raise ValueError('unknown data item: %s' % name)

    dst_root = ensure_data_root()
    dst = os.path.join(dst_root, name)
    src = os.path.join(app_root(), name)

    if os.path.abspath(src) == os.path.abspath(dst):
        return dst
    if not os.path.exists(src):
        return dst
    if not os.path.exists(dst):
        _copy_missing(src, dst)
        return dst

    if _mtime(src) > _mtime(dst) + 1:
        _replace(src, dst)
    return dst


def migrate_from_app_root() -> List[str]:
    """老用户升级：把安装目录里的旧数据搬到用户数据目录。

    返回被复制/更新的条目名，便于日志与自检。
    """
    src_root = app_root()
    dst_root = ensure_data_root()
    if os.path.abspath(src_root) == os.path.abspath(dst_root):
        return []

    changed: List[str] = []
    for name in DATA_FILES + DATA_DIRS:
        src = os.path.join(src_root, name)
        if not os.path.exists(src):
            continue
        dst = os.path.join(dst_root, name)
        before = _snapshot(dst)
        try:
            resolve(name)
        except ValueError:
            continue
        if _snapshot(dst) != before:
            changed.append(name)
    return changed


def describe() -> List[Tuple[str, str]]:
    """(条目名, 实际路径) 列表，给「打开数据目录」和排障用。"""
    return [(name, os.path.join(data_root(), name)) for name in DATA_FILES + DATA_DIRS]


# .env 模板内嵌在代码里，不依赖随包的 env.example 文件。
# 好处：打包时不用把含 PASSWORD 字样的模板塞进安装目录（很多安全软件会直接拦），
# 用户第一次打开就在数据目录看到一个带注释的空壳，直接改或者用界面加账号都行。
ENV_TEMPLATE = """# MRS助手 账号配置
#
# 每个账号一组 ACCOUNT_<序号>_<字段>，序号从 1 开始，可以不连续。
# 更推荐用界面上的「账号管理 -> 添加账号」，会自动写到这里。
#
# ACCOUNT_1_EMAIL=you@outlook.com
# ACCOUNT_1_PASSWORD=your-password
# ACCOUNT_1_TOTP_SECRET=
# ACCOUNT_1_GEO_LOCALE=CN
# ACCOUNT_1_LANG_CODE=zh-CN
#
# 代理（可选）：
# ACCOUNT_1_PROXY_URL=http://127.0.0.1
# ACCOUNT_1_PROXY_PORT=7890
"""


def ensure_env_template() -> str:
    """数据目录里没有 .env 时，写一份带注释的模板。返回 .env 路径。"""
    path = os.path.join(ensure_data_root(), '.env')
    if os.path.exists(path):
        return path
    try:
        with open(path, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(ENV_TEMPLATE)
    except OSError:
        pass
    return path


if __name__ == '__main__':
    print('安装目录:', app_root())
    print('数据目录:', data_root())
    for name, path in describe():
        state = '存在' if os.path.exists(path) else '缺失'
        print('  %-20s %-8s %s' % (name, state, path))
