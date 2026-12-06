#!/bin/bash
# 源码方式启动（不打包），双击即可。
# 首次使用会自己建 .venv 并装依赖。
set -e
cd "$(dirname "$0")/.."

if [ ! -x .venv/bin/python ]; then
  echo "首次启动，正在创建虚拟环境…"
  python3 -m venv .venv
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q customtkinter pillow pyinstaller
fi

if [ ! -f dist/index.js ]; then
  echo "尚未编译 node 后端，正在构建…"
  npm install --no-audit --no-fund
  npm run build
fi

exec .venv/bin/python gui/app.py
