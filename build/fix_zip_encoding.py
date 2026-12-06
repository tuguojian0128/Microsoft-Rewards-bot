# -*- coding: utf-8 -*-
"""原地修正 ditto 生成的 zip 里中文文件名的编码标记。

macOS 的 ditto 会把文件名按 UTF-8 字节写进 zip，但**不设置**通用位标记的
第 11 位（EFS / UTF-8 flag）。Archive Utility 靠猜能打开，Python / Windows
资源管理器 / 7-Zip 则会按 CP437 解读，出现「MRSσè⌐µëï.app」这种乱码。

这里把每个条目名按 CP437 编回原始字节、再按 UTF-8 解码，重打一遍并置上
UTF-8 标记。目录、符号链接（external_attr 里的 S_IFLNK）、时间戳、压缩方式
全部原样保留，__MACOSX 资源分支也保留。

用法： python fix_zip_encoding.py <zip 路径>
"""
import os
import sys
import zipfile


def fix_name(name: str) -> str:
    raw = name.encode('cp437')          # zipfile 对无 EFS 标记的条目用 cp437 解码
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        return name                      # 本来就是纯 ASCII


def main() -> int:
    if len(sys.argv) != 2:
        print('用法: python fix_zip_encoding.py <zip 路径>', file=sys.stderr)
        return 2
    src = os.path.abspath(sys.argv[1])
    tmp = src + '.utf8.tmp'
    changed = 0
    with zipfile.ZipFile(src, 'r') as zin, zipfile.ZipFile(tmp, 'w') as zout:
        zout.comment = zin.comment
        for info in zin.infolist():
            new_name = fix_name(info.filename)
            if new_name != info.filename:
                changed += 1
            ni = zipfile.ZipInfo(new_name, info.date_time)
            ni.create_system = info.create_system
            ni.create_version = info.create_version
            ni.extract_version = info.extract_version
            ni.external_attr = info.external_attr
            ni.internal_attr = info.internal_attr
            ni.compress_type = info.compress_type
            ni.flag_bits = (info.flag_bits | 0x800) & ~0x1  # 置 UTF-8，清加密位
            ni.extra = info.extra
            ni.comment = info.comment
            zout.writestr(ni, zin.read(info))
    os.replace(tmp, src)
    with zipfile.ZipFile(src) as z:
        bad = z.testzip()
        tops = sorted({n.split('/')[0] for n in z.namelist()})
    print(f'zip 编码修正完成：{changed} 个非 ASCII 条目，顶层 = {tops}，CRC 校验 = {bad or "通过"}')
    return 0 if bad is None else 1


if __name__ == '__main__':
    sys.exit(main())
