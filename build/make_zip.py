# -*- coding: utf-8 -*-
"""UTF-8 安全的目录打包（Windows 侧替代 Compress-Archive）。

Compress-Archive 在中文 Windows 上会按 CP936 写文件名、又不置 UTF-8 标记，
换台机器解压就出现乱码。这里统一用 zipfile 写：非 ASCII 名强制 UTF-8 + EFS 标记，
目录条目、时间戳、执行权限都按 Unix 约定写好，大文件流式拷贝不占内存。

用法： python make_zip.py <源目录> <输出 zip>
"""
import os
import shutil
import stat
import sys
import time
import zipfile


def main() -> int:
    if len(sys.argv) != 3:
        print('用法: python make_zip.py <源目录> <输出 zip>', file=sys.stderr)
        return 2
    src = os.path.abspath(sys.argv[1])
    dst = os.path.abspath(sys.argv[2])
    if not os.path.isdir(src):
        print(f'源目录不存在: {src}', file=sys.stderr)
        return 1
    base = os.path.dirname(src)
    tmp = dst + '.tmp'
    count = 0
    with zipfile.ZipFile(tmp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for root, dirs, files in os.walk(src):
            dirs.sort()
            files.sort()
            for name in dirs + files:
                path = os.path.join(root, name)
                arc = os.path.relpath(path, base).replace(os.sep, '/')
                st = os.lstat(path)
                mtime = time.localtime(st.st_mtime)[:6]
                is_dir = stat.S_ISDIR(st.st_mode)
                zi = zipfile.ZipInfo(arc + '/' if is_dir else arc, mtime)
                zi.create_system = 3
                zi.external_attr = ((0o40775 if is_dir else 0o644 | (0o111 if st.st_mode & 0o111 else 0)) << 16)
                if is_dir:
                    zi.external_attr |= 0x10
                zi.compress_type = zipfile.ZIP_STORED if is_dir else zipfile.ZIP_DEFLATED
                if not arc.isascii():
                    zi.flag_bits |= 0x800
                if is_dir:
                    z.writestr(zi, b'')
                else:
                    with open(path, 'rb') as fh, z.open(zi, 'w') as out:
                        shutil.copyfileobj(fh, out, 1024 * 1024)
                count += 1
    os.replace(tmp, dst)
    with zipfile.ZipFile(dst) as z:
        bad = z.testzip()
    print(f'zip 完成：{count} 个条目，{os.path.getsize(dst) / 1024 / 1024:.1f} MB，CRC = {bad or "通过"}')
    return 0 if bad is None else 1


if __name__ == '__main__':
    sys.exit(main())
