# license_keys.py
# -*- coding:utf-8 -*-
"""授权码白名单（明文，**不进开源仓库**）。

这一个文件就是全部开关：
- 加码：加一行 'XXXX-XXXX-XXXX-XXXX'
- 作废：删掉对应那行
- 比较时忽略大小写、空格和横杠

改完要重新打包（build/build_macos.sh 或 build/build_windows.ps1），
装到别人机器上的包才会带新码；自己用源码跑的话，重启窗口就生效。
"""

VALID_LICENSE_CODES = {
    '976449312',
}
