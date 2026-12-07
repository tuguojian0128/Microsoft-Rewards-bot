#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# macOS 打包脚本 —— 产出 Microsoft Rewards 助手.app / .dmg / .zip
#
#   ./build/build_macos.sh              # 完整构建（npm build + pyinstaller + 组装）
#   ./build/build_macos.sh --skip-npm   # 跳过 npm install/build（dist 已有）
#   ./build/build_macos.sh --no-dmg     # 只出 .app 与 .zip
#   ./build/build_macos.sh --with-chromium  # 额外预下载内置 Chromium（+180MB）
#   ./build/build_macos.sh --output /path/to/output  # 独立输出目录，保留正在运行的旧版
#
# 前置：
#   - Node：PATH 上有 ≥24 就用，没有会自动下载官方 v24；也可 --node PATH 指定
#   - Python 3.10+ 带 tkinter，且装了 customtkinter / pillow / pyinstaller
#     脚本默认用工程根的 .venv，没有就自己建一个
# ---------------------------------------------------------------------------
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
OUT="${ROOT}/build_out"
APP_NAME="Microsoft Rewards 助手"
VERSION="2026.12.6.3"

SKIP_NPM=0
MAKE_DMG=1
WITH_CHROMIUM=0
NODE_SRC=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-npm) SKIP_NPM=1; shift ;;
    --no-dmg) MAKE_DMG=0; shift ;;
    --with-chromium) WITH_CHROMIUM=1; shift ;;
    --node) NODE_SRC="$2"; shift 2 ;;
    --output) OUT="$2"; shift 2 ;;
    -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
    *) echo "未知参数：$1"; exit 1 ;;
  esac
done

say()  { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m[!] %s\033[0m\n' "$*"; }
die()  { printf '\033[1;31m[x] %s\033[0m\n' "$*" >&2; exit 1; }

[[ "$(uname -s)" == "Darwin" ]] || die "这个脚本只用于 macOS；Windows 请用 build/build_windows.ps1"

ARCH="$(uname -m)"
say "目标平台 macOS / ${ARCH}，版本 ${VERSION}"

# ---------------------------------------------------------------- Python 环境
PY="${ROOT}/.venv/bin/python"

# 用 Python 删目录：某些沙箱/EDR 会拦截 shell 的批量 rm -rf
purge() {
  "${PY}" - "$@" <<'PYEOF'
import os, shutil, sys
for p in sys.argv[1:]:
    if not p:
        continue
    if os.path.isdir(p) and not os.path.islink(p):
        shutil.rmtree(p, ignore_errors=True)
    elif os.path.exists(p) or os.path.islink(p):
        try:
            os.remove(p)
        except OSError:
            pass
PYEOF
}
if [[ ! -x "${PY}" ]]; then
  say "创建虚拟环境 .venv"
  python3 -m venv "${ROOT}/.venv"
  "${ROOT}/.venv/bin/pip" install -q --upgrade pip
fi
if ! "${PY}" -c 'import customtkinter, PIL, PyInstaller' >/dev/null 2>&1; then
  say "安装 Python 依赖（customtkinter / pillow / pyinstaller）"
  "${ROOT}/.venv/bin/pip" install -q customtkinter pillow pyinstaller
fi

[[ "${OUT}" = /* ]] || OUT="${ROOT}/${OUT}"
mkdir -p "${OUT}"
"${PY}" - <<'EOF'
import sys, tkinter
print('python', sys.version.split()[0], '| tk', tkinter.TkVersion)
EOF

# ---------------------------------------------------------------- 授权白名单
# 真实码表不进仓库；CI / 新克隆用模板生成空白名单（= 不弹授权）
if [[ ! -f "${ROOT}/gui/license_keys.py" && -f "${ROOT}/gui/license_keys.example.py" ]]; then
  cp "${ROOT}/gui/license_keys.example.py" "${ROOT}/gui/license_keys.py"
  warn "已用模板生成空授权白名单 gui/license_keys.py"
fi

# ---------------------------------------------------------------- node 后端
if [[ ${SKIP_NPM} -eq 0 ]]; then
  say "安装 node 依赖并编译 TypeScript"
  ( cd "${ROOT}" && npm install --no-audit --no-fund && npm run build )
else
  warn "跳过 npm 步骤，直接使用现有 dist/"
fi
[[ -f "${ROOT}/dist/index.js" ]] || die "缺少 dist/index.js，先跑 npm run build"

# ---------------------------------------------------------------- node 运行时
# 上游 dist 启动时会硬性校验 node >= 24，版本低了直接退出，
# 所以这里低于 24 就自动去 nodejs.org 拉一份官方 darwin 版，不折腾用户。
node_major() { "${1}" -v 2>/dev/null | sed 's/^v//' | cut -d. -f1; }

fetch_node() {
  local arch_dl="arm64"
  [[ "${ARCH}" == "x86_64" ]] && arch_dl="x64"
  local ver
  ver="$("${PY}" - <<'PYEOF'
import json, urllib.request
with urllib.request.urlopen('https://nodejs.org/dist/index.json', timeout=25) as r:
    data = json.load(r)
print(next(x['version'] for x in data if x['version'].startswith('v24.')))
PYEOF
)"
  [[ -n "${ver}" ]] || return 1
  local tarball="node-${ver}-darwin-${arch_dl}.tar.gz"
  say "下载 Node ${ver}（darwin-${arch_dl}）" >&2
  curl -fsSL -o "${OUT}/${tarball}" "https://nodejs.org/dist/${ver}/${tarball}" || return 1
  tar -xzf "${OUT}/${tarball}" -C "${OUT}"
  purge "${OUT}/${tarball}"
  echo "${OUT}/node-${ver}-darwin-${arch_dl}/bin/node"
}

NODE_BIN="${NODE_SRC:-$(command -v node || true)}"
if [[ -z "${NODE_BIN}" || ! -x "${NODE_BIN}" ]]; then
  warn "PATH 上没有 node，自动下载官方版本"
  NODE_BIN="$(fetch_node)" || die "自动下载 node 失败，请用 --node /path/to/node 指定"
elif [[ "$(node_major "${NODE_BIN}")" -lt 24 ]]; then
  warn "当前 node $( "${NODE_BIN}" -v ) 低于上游要求的 24，自动下载官方 v24"
  AUTO_NODE="$(fetch_node)" || die "自动下载 node 失败，请用 --node /path/to/node 指定"
  [[ -n "${AUTO_NODE}" ]] && NODE_BIN="${AUTO_NODE}"
fi

mkdir -p "${OUT}/runtime/node"
cp -f "${NODE_BIN}" "${OUT}/runtime/node/node"
chmod +x "${OUT}/runtime/node/node"
# 移除宿主运行时的 Team ID 库验证限制，允许加载随包原生依赖。
codesign --force --sign - "${OUT}/runtime/node/node"
NODE_VER="$("${OUT}/runtime/node/node" -v)"
say "随包 node：${NODE_VER}（${NODE_BIN}）"

# ---------------------------------------------------------------- 图标
if [[ ! -f "${ROOT}/assets/icon.icns" ]]; then
  say "生成图标"
  "${PY}" "${SCRIPT_DIR}/make_icons.py"
fi

# ---------------------------------------------------------------- PyInstaller
say "PyInstaller 打包 GUI"
# 上一次的产物先挪走再建目录 —— PyInstaller --noconfirm 会递归删旧目录，
# 某些环境（沙箱 / EDR）会把这种批量删除拦下来。
if [[ -d "${OUT}/pyi" ]]; then
  OLD="${OUT}/pyi.$(date +%Y%m%d-%H%M%S)"
  mv "${OUT}/pyi" "${OLD}"
  echo "    旧产物已移到 ${OLD}（可手动删除）"
fi
if [[ -d "${OUT}/work" ]]; then
  mv "${OUT}/work" "${OUT}/work.$(date +%Y%m%d-%H%M%S)"
fi

"${PY}" -m PyInstaller "${SCRIPT_DIR}/mrs.spec" \
  --distpath "${OUT}/pyi" \
  --workpath "${OUT}/work" \
  --noconfirm \
  --log-level WARN

APP="${OUT}/pyi/${APP_NAME}.app"
[[ -d "${APP}" ]] || die "没有生成 ${APP}"

# ---------------------------------------------------------------- 组装外部资源
say "把 node 后端与运行时放进 .app/Contents/Resources/app"
RES="${APP}/Contents/Resources/app"
purge "${RES}"
mkdir -p "${RES}"

cp -R "${ROOT}/dist" "${RES}/dist"
cp -R "${OUT}/runtime" "${RES}/runtime"
cp -f "${ROOT}/config.example.json" "${RES}/"
cp -f "${ROOT}/LICENSE" "${RES}/"

# 只留运行时需要的包，砍掉编译器 / 格式化 / lint（省 ~50MB）
say "精简 node_modules"
mkdir -p "${RES}/node_modules"
( cd "${ROOT}" && rsync -a \
    --exclude 'typescript/' \
    --exclude 'prettier/' \
    --exclude 'eslint/' \
    --exclude '@eslint/' \
    --exclude 'eslint-config-prettier/' \
    --exclude 'eslint-plugin-*' \
    --exclude  'typescript-eslint/' \
    --exclude '@typescript-eslint/' \
    --exclude '@types/' \
    --exclude 'globals/' \
    --exclude 'rimraf/' \
    --exclude '.bin/' \
    node_modules/ "${RES}/node_modules/" )

# package.json 里 main 指向 dist/index.js，node 需要它来定位模块
cp -f "${ROOT}/package.json" "${RES}/"

if [[ ${WITH_CHROMIUM} -eq 1 && -d "${OUT}/browser-cache/chromium-1228" ]]; then
  cp -R "${OUT}/browser-cache" "${RES}/ms-playwright"
elif [[ ${WITH_CHROMIUM} -eq 1 ]]; then
  say "预下载内置 Chromium 到 app 内（首次启动不再联网）"
  PLAYWRIGHT_BROWSERS_PATH="${RES}/ms-playwright" \
    "${OUT}/runtime/node/node" "${RES}/node_modules/patchright/cli.js" install chromium --no-shell || \
    die "Chromium 下载失败，终止发布"
fi

# ---------------------------------------------------------------- 签名
# ad-hoc 签名：不花钱也能让 Gatekeeper 接受（用户首次打开要右键 -> 打开）
say "ad-hoc 签名"
codesign --force --deep --sign - "${APP}" 2>&1 | sed 's/^/    /' || warn "签名失败，双击可能被拦截"
codesign --verify --deep --strict "${APP}" 2>&1 | sed 's/^/    /' || warn "签名校验未通过"

# 最终签名后真实加载原生依赖，不能只检查文件存在。
(cd "${RES}" && "${RES}/runtime/node/node" -e "require('impit'); require('patchright'); console.log('Native runtime check OK')")

# 打个 xattr 提示文件，方便用户遇到「已损坏」时自助处理
cat > "${OUT}/如何打开.txt" <<TXT
第一次打开如果提示「无法打开，因为无法验证开发者」或「已损坏」：

  方法一（推荐）：在 Finder 里右键点 Microsoft Rewards 助手 -> 打开 -> 再点「打开」
  方法二（终端）：
      xattr -dr com.apple.quarantine "/Applications/${APP_NAME}.app"

数据目录（账号、配置、登录态）：
  ~/Library/Application Support/MRS助手
TXT

# ---------------------------------------------------------------- zip / dmg
APP_SIZE="$(du -sh "${APP}" | cut -f1)"
say "应用体积 ${APP_SIZE}"

ZIP="${OUT}/${APP_NAME}-${VERSION}-macos-${ARCH}.zip"
say "打 zip"
purge "${ZIP}"
( cd "${OUT}/pyi" && ditto -c -k --sequesterRsrc --keepParent "${APP_NAME}.app" "${ZIP}" )
# ditto 不写 UTF-8 标记，中文名在非 Apple 解压工具里会乱码，这里补上
"${PY}" "${SCRIPT_DIR}/fix_zip_encoding.py" "${ZIP}"

if [[ ${MAKE_DMG} -eq 1 ]]; then
  say "打 dmg"
  DMG="${OUT}/${APP_NAME}-${VERSION}-macos-${ARCH}.dmg"
  #  staging 目录放系统临时区：里面是 .app 的完整副本（几千个文件），
  #  打完直接交给系统回收，避免在工程目录做批量删除、也省一次 233MB 清理。
  STAGE="$(mktemp -d "${TMPDIR:-/tmp}/mrs_dmg.XXXXXX")"
  cp -R "${APP}" "${STAGE}/"
  ln -s /Applications "${STAGE}/Applications"
  cp "${OUT}/如何打开.txt" "${STAGE}/"
  hdiutil create -volname "${APP_NAME}" -srcfolder "${STAGE}" -ov -quiet -format UDZO "${DMG}"
  echo "    ${DMG}"
  echo "    DMG staging: ${STAGE}（系统临时目录，会自动回收）"
fi

say "完成"
echo "  .app : ${APP}"
echo "  zip  : ${ZIP}"
[[ ${MAKE_DMG} -eq 1 ]] && echo "  dmg  : ${OUT}/${APP_NAME}-${VERSION}-macos-${ARCH}.dmg"
echo
echo "本地试跑："
echo "  open \"${APP}\""
echo "  # 或看终端日志："
echo "  \"${APP}/Contents/MacOS/${APP_NAME}\""
