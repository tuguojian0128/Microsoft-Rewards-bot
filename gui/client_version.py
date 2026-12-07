# -*- coding: utf-8 -*-
"""客户端版本号 —— 改版本只改这里。

新版本发布时把 APP_VERSION 改成新版本号即可（点分数字，段数不限，
例如 2026.10.19 / 2026.10.19.1）。这个值用于和版本接口的 Version 字段
比对，决定要不要弹更新提示：服务器更大就提示，相等或更小则忽略。

发版时记得同步这四处：

  gui/client_version.py       APP_VERSION
  build/mrs.spec              APP_VERSION
  build/build_macos.sh        VERSION
  build/build_windows.ps1     $Version

程序显示名沿用上游，打包文件名用「MRS助手」。
"""

# 当前客户端版本（与服务器接口的 Version 字段直接比较）
APP_VERSION = '2026.12.6.3'

# 版本接口里的工具名，对应 https://api.hs2049.cn/tools/<TOOL_NAME>
TOOL_NAME = 'MicrosoftRewards'

# 程序显示名
APP_NAME = 'Microsoft Rewards 助手'
