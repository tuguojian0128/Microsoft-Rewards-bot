# Microsoft Rewards 助手 · zp 二开版

当前版本：**2026.12.6**。Windows 与 macOS 使用同一套 GUI 和内置中文字体。

- 羊毛群：志鹏.羊毛大学，QQ群号 **976449312**
- 入群：https://qm.qq.com/q/DjWIh6HLMW
- 当前卡密：`976449312`，首次开始任务时输入。
- 在线更新已移除，后续通过 Release 下载离线包更新。
- 下载：本仓库 Releases，macOS Apple 芯片使用 DMG/ZIP，Windows x64 使用便携 ZIP，解压后运行 MRS助手.exe。
- 后端基于 Microsoft-Rewards-Script，GPL-3.0-or-later；字体许可证见 assets/fonts/OFL.txt。原目录附带的 MIT 声明保存在 LICENSE-MIT-original.txt。

> 下文保留开发过程说明，其中旧版本号、体积和历史验证记录仅供参考，以当前 Release 为准。

## MRS助手 双平台构建工程

把 `MRS助手-26.12.5.1` 的源码拆成**同一份代码、两套产物**：macOS 的 `.app` / `.dmg` / `.zip`，Windows 的便携目录 + `MRS助手.exe` / `.zip`。Node 后端（`src/` 78 个 TS → `dist/`）两个平台共用，Python GUI 层通过 `gui/platform_compat.py` 抹平差异。

版本：`2026.12.5.1`（与手上的 exe 一致，四处同步见 `gui/client_version.py` 注释）。

---

## 目录

| 路径 | 作用 |
|---|---|
| `src/` `package.json` `tsconfig.json` | Node 后端 TypeScript 源码，GPL-3.0 上游二改 |
| `gui/app.py` | 主窗口（约 1470 行），账号/配置/日志/更新/托盘 |
| `gui/platform_compat.py` | 平台抽象：路径、字体、DPI、进程隐藏、开机自启、关机、浏览器探测 |
| `gui/runner.py` | 拉起 `node dist/index.js`，设 `PLAYWRIGHT_BROWSERS_PATH`，流式读日志 |
| `gui/user_data.py` | 用户数据目录与老版本数据迁移 |
| `gui/authorization_utils.py` `license_keys.example.py` | 授权门槛（白名单为空 = 不弹窗） |
| `build/mrs.spec` | PyInstaller 配置，Windows 走 `COLLECT`、macOS 走 `BUNDLE` |
| `build/build_macos.sh` | macOS 一键打包 |
| `build/build_windows.ps1` | Windows 一键打包 |
| `.github/workflows/build-windows.yml` | GitHub Actions：在 Windows runner 上自动产出 exe |

---

## 平台差异怎么处理的

| 项目 | Windows | macOS |
|---|---|---|
| 用户数据目录 | `%LOCALAPPDATA%\MRS助手` | `~/Library/Application Support/MRS助手` |
| 安装目录（只读） | exe 所在目录 | `MRS助手.app/Contents/Resources/app` |
| Node | 随包 `runtime/node/node.exe` | 随包 `runtime/node/node` |
| 字体 | Microsoft YaHei UI / Consolas | PingFang SC / Menlo |
| DPI | `windll.shcore.SetProcessDpiAwareness(1)` | 系统自动，no-op |
| 开机自启 | `HKCU\...\Run` 注册表 | `~/Library/LaunchAgents/*.plist` + launchctl |
| 跑完关机 | `shutdown /s /t 60` | `osascript` 授权 / `sudo shutdown -h now` |
| 浏览器占用检测 | `tasklist` 过滤 `msedge` | `pgrep -fl "Microsoft Edge"` |
| 打开目录 | `os.startfile` | `open` / `open -R` |
| 后台进程 | `CREATE_NO_WINDOW` | 普通 Popen |
| 签名 | SmartScreen 提示「更多信息 → 仍要运行」 | ad-hoc `codesign -s -`，右键打开 |

`.env`、`config.json`、`sessions/` 一律写用户数据目录，**不写进 .app 或 exe 所在目录**（macOS 的 .app 可能被放在只读的 /Applications，Windows 装在 Program Files 同理）。GUI 与 Node 后端都通过 `MRS_DATA_DIR`/同一套 `data_root()` 算出同一个目录，避免读写两份账号。

---

## macOS 构建（本机已跑通）

```bash
cd mrs_build
./build/build_macos.sh                       # 完整：npm install + tsc + 打包 + dmg + zip
./build/build_macos.sh --skip-npm            # dist/ 已有，只重新打包
./build/build_macos.sh --node /path/to/node  # 指定随包 node（要求 ≥ 24）
./build/build_macos.sh --with-chromium       # 额外预下载 Chromium（+180MB，首次启动免联网）
./build/build_macos.sh --no-dmg              # 只出 .app 与 .zip
```

脚本会自行：建 `.venv`、装 `customtkinter / pillow / pyinstaller`、发现 PATH 上 node < 24 就自动下载官方 darwin v24、`rsync` 精简 `node_modules`（去掉 tsc/eslint/prettier，省约 50MB）、ad-hoc 签名、修 zip 的中文名 UTF-8 标记、打 DMG、打印自检结果。

开发态直接双击 `build/run_dev_macos.command`，或：

```bash
.venv/bin/python gui/app.py
MRS_SELFTEST=1 .venv/bin/python gui/app.py     # 只跑自检，不开窗口
```

产物在 `build_out/`：`MRS助手-2026.12.5.1-macos-arm64.zip`（75MB）、同名 `.dmg`（108MB，拖进 Applications 即可）、`pyi/MRS助手.app`（解压后 233MB）。历次构建的 `pyi.*` / `work.*` 被移到 `build_out/_history/`（约 1.4GB），确认不需要后自行删除即可。

首次打开若提示「已损坏 / 无法验证开发者」：

```bash
xattr -dr com.apple.quarantine "/Applications/MRS助手.app"
```

---

## Windows 构建

PyInstaller **不能跨平台**编译 Windows exe，必须在 Windows 机器（或 Windows CI）上跑。两种方式：

### 本机 Windows（PowerShell）

```powershell
cd mrs_build
powershell -ExecutionPolicy Bypass -File build\build_windows.ps1
powershell -ExecutionPolicy Bypass -File build\build_windows.ps1 -SkipNpm
powershell -ExecutionPolicy Bypass -File build\build_windows.ps1 -Node C:\node24\node.exe
powershell -ExecutionPolicy Bypass -File build\build_windows.ps1 -WithChromium
```

前置：Python 3.10+（带 tcl/tk）、npm 可用。脚本自动建 `.venv`、装依赖、PATH 上没有 Node 24 就从 nodejs.org 下载官方 win-x64 / win-arm64、编译 TS、打包、精简 `node_modules`、跑一次无窗口自检、用 Python zipfile 打 UTF-8 zip。

产物：`build_out/MRS助手-2026.12.5.1-win-x64/`（双击里面的 `MRS助手.exe`）与同名 `.zip`。

### 没有 Windows 机器：GitHub Actions

把 `mrs_build/` 推到仓库，`.github/workflows/build-windows.yml` 会在 `windows-latest` 上执行同一脚本，产物在 Actions 页的 **Artifacts → MRS助手-win-x64** 下载；打 `v*` tag 还会自动挂到 Release。也可以手动在 Actions 页点 `Run workflow`。CI 会先装 Python 3.12 与 Node 24，构建末尾自动跑一次无窗口自检。

Windows 侧脚本在 macOS 上只做了静态检查（UTF-8 BOM、括号配对、Python 辅助脚本实跑、workflow YAML 解析通过），**没有在 Windows 实机编译过**——PyInstaller 不支持跨平台，第一次跑建议看 CI 日志确认 `MRS助手.exe` 生成。

---

## 自检结果（本机实测）

打包版 `MRS_SELFTEST=1` 全部通过：

```
版本 v2026.12.5.1 / 平台 macos / 运行方式 打包 / node 版本 v24.23.0
安装目录 .../MRS助手.app/Contents/Resources/app
数据目录 ~/Library/Application Support/MRS助手
Chrome: /Applications/Google Chrome.app/Contents/MacOS/Google Chrome
dist/index.js 存在 / 随包 node 存在 / 授权: 已授权
[OK] customtkinter 可导入 / config.example.json 在 / dist/index.js 在
[OK] node_modules 在 / node 可执行 / 数据目录可写
结论: 全部通过
```

DMG 挂载实测：卷名 `MRS助手`，内含 app、Applications 快捷方式与「如何打开.txt」，`dist/index.js` 可读。zip 用 Python `zipfile` 校验 10398 个条目 CRC 全通过，非 ASCII 条目均带 UTF-8 标记（Windows / 7-Zip 解压不会乱码）。

端到端跑随包 Node `v24.23.0` 执行 `dist/index.js`，输出：

```
[MAIN] [ERROR] No accounts found in environment. Set at least one ACCOUNT_N_EMAIL (see env.example).
```

即运行时、`node_modules`、`dist`、用户目录里的 `.env`/`config.json` 全部打通，只因为没有添加账号而按预期退出。加账号后即进入正常任务流程。

---

## 界面优化（macOS 实机截图迭代）

原先 customtkinter 的默认主题把整屏铺成 `gray86` 灰底，卡片是 `#F4F6FA` 灰蓝块，提示文字还居中，整体像旧式 Windows 程序。现在统一到 `gui/ui_theme.py`：

| 项 | 优化后 |
|---|---|
| 底色 | 窗口 `#F4F6FA` 近白冷灰、面板/卡片纯白 + `#E3E9F1` 细边框 |
| 文字 | 主 `#1B2733` / 次 `#33445C` / 说明 `#6B7A8D` 三级，替换掉散落各处的 `'gray50'` |
| 选中态 | 分段按钮蓝底白字、未选浅底深字；任务卡片按勾选自动切淡蓝底 + 蓝边，白底即未启用 |
| 字号 | 正文 13→14、说明 11→12、标题 17→19，新增 15 号分区标题 |
| 布局 | 去掉「任务开关」灰色标题条，改成标题 + 「已启用 N/12」徽标；提示文字左对齐；运行选项收进圆角面板 |
| 按钮 | 主操作保留蓝底，次要操作改成描边透明（取消 / 重新载入 / 清空） |
| 窗口 | `1120x880`，12 张卡片 4 行一次看全，不再裁掉最后一行 |

实现方式是启动时把配色覆盖进 `ThemeManager.theme` 内存字典（不额外依赖主题 json 文件，PyInstaller 无需加 datas）；分段按钮的「选中白字 / 未选深字」由 `ui_theme.style_segmented()` 在每次切换后重刷，因为 CTk 只给整组按钮一个字色。

`MRS_TAB=任务设置` 可让窗口停在指定标签页，方便截图和排障。前后对比见 `assets/ui_before_after.png`，单张新版见 `assets/ui_after.png`。

## 已知边界 / 可选增强

- **浏览器**：默认优先用系统 Chrome / Edge，若都没有，`patchright` 首次运行会下载 Chromium 到 `<数据目录>/ms-playwright`。想完全离线分发就带 `--with-chromium` / `-WithChromium`。
- **macOS 签名**：当前是 ad-hoc 签名，能消除「已损坏」但 Gatekeeper 仍需右键打开。要无提示分发需 Apple Developer 签名 + 公证（`xcrun notarytool`）。
- **Windows 单文件**：现在是 onedir 便携目录（启动更快、杀软误报低、node 后端可单独升级）。要压成单个 exe，把 `mrs.spec` 的 `COLLECT` 换成 `EXE(..., a.binaries, a.datas, ...)` 并在脚本里改拷贝路径，但 200MB+ 的单文件每次启动要解压，不推荐。
- **授权**：`gui/license_keys.py` 是明文本地白名单，仓库里只放 `license_keys.example.py`（空集合 = 不弹窗）。填码后该文件被 `.gitignore` 排除，重新打包即可生效。
- **自动更新**：`update_checker.py` 只提示并打开下载页，没做自替换。要做静默升级需另写下载 + 校验 + 替换逻辑。

## 双平台界面一致性（2026-12-06）

Windows 与 macOS 随包加载同一套 MRS Sans SC 字体（由 Noto Sans SC 派生，许可证见 assets/fonts/OFL.txt），常规与粗体均进程内注册。任务卡片使用等宽三列。Windows 11 Parallels 与 macOS 已运行同一份源码，四个标签页在应用缩放 1.0 / 1.25 / 1.5 下的可见控件边界检查通过；截图与结果位于 build_out/ui-check。此检查不等同于 Windows 安装包及真实系统 DPI 切换验收，也不覆盖卡密弹窗。系统标题栏及字体抗锯齿仍由平台决定。

复查脚本：build/check_ui_layout.py；Windows 交互会话启动脚本：build/run_ui_check_windows.ps1。
