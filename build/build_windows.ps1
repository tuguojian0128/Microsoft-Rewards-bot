<#
.SYNOPSIS
    Build MRS Assistant for Windows (portable folder + zip).

.DESCRIPTION
    Produces:
        build_out\Microsoft Rewards 助手-<ver>-win-x64\        <- portable folder, double-click Microsoft Rewards 助手.exe
        build_out\Microsoft Rewards 助手-<ver>-win-x64.zip     <- distributable archive

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File build\build_windows.ps1
    powershell -ExecutionPolicy Bypass -File build\build_windows.ps1 -SkipNpm
    powershell -ExecutionPolicy Bypass -File build\build_windows.ps1 -Node C:\node\node.exe
#>
param(
    [switch]$SkipNpm,
    [switch]$WithChromium,
    [string]$Node = ''
)

$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$Root      = Split-Path -Parent $ScriptDir
$Out       = Join-Path $Root 'build_out'
$AppName   = 'Microsoft Rewards 助手'
$Version   = '2026.12.6.1'
$Arch      = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'x64' }

function Say  ($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }
function Warn ($m) { Write-Host "[!] $m" -ForegroundColor Yellow }
function Die  ($m) { Write-Host "[x] $m" -ForegroundColor Red; exit 1 }

Say "Target Windows / $Arch, version $Version"

if (-not (Test-Path $Out)) { New-Item -ItemType Directory -Path $Out | Out-Null }

# ---------------------------------------------------------------- Python env
$Py = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $Py)) {
    Say 'Creating virtual environment .venv'
    python -m venv (Join-Path $Root '.venv')
    if (-not (Test-Path $Py)) { Die 'python -m venv failed; install Python 3.10+ (with tcl/tk) first' }
    & (Join-Path $Root '.venv\Scripts\pip.exe') install -q --upgrade pip
}
# native command failures must not abort the script, so probe with try/catch
$hasDeps = $false
try {
    & $Py -c "import customtkinter, PIL, PyInstaller" 2>$null
    $hasDeps = ($LASTEXITCODE -eq 0)
} catch { $hasDeps = $false }

if (-not $hasDeps) {
    Say 'Installing Python dependencies'
    & (Join-Path $Root '.venv\Scripts\pip.exe') install -q customtkinter pillow pyinstaller
}
& $Py -c "import sys, tkinter; print('python', sys.version.split()[0], '| tk', tkinter.TkVersion)"

# ---------------------------------------------------------------- license whitelist
# 真实码表不进仓库；CI / 新克隆用模板生成空白名单（= 不弹授权）
$Tpl = Join-Path $Root 'gui\license_keys.example.py'
$Keys = Join-Path $Root 'gui\license_keys.py'
if ((Test-Path $Tpl) -and -not (Test-Path $Keys)) {
    Copy-Item $Tpl $Keys
    Warn 'Generated empty gui\license_keys.py from template'
}

# ---------------------------------------------------------------- node backend
if (-not $SkipNpm) {
    Say 'Installing node modules and compiling TypeScript'
    Push-Location $Root
    try {
        npm install --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { Die 'npm install failed' }
        npm run build
        if ($LASTEXITCODE -ne 0) { Die 'npm run build failed' }
    } finally { Pop-Location }
} else {
    Warn 'Skipping npm steps, reusing existing dist\'
}
if (-not (Test-Path (Join-Path $Root 'dist\index.js'))) { Die 'dist\index.js missing, run npm run build' }

# ---------------------------------------------------------------- node runtime
# 上游 dist 启动时硬性校验 node >= 24。PATH 上没有或版本太低时，
# 自动从 nodejs.org 下载官方 win-x64 / win-arm64 的 zip，不需要用户预装 Node。
function Get-Node24 {
    $dlArch = if ($Arch -eq 'arm64') { 'win-arm64' } else { 'win-x64' }
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $index = Invoke-RestMethod -Uri 'https://nodejs.org/dist/index.json' -TimeoutSec 30
        $ver = ($index | Where-Object { $_.version -like 'v24.*' } | Select-Object -First 1).version
        if (-not $ver) { throw 'no v24 release found in nodejs.org index' }
        $pkg = "node-$ver-$dlArch"
        $zip = Join-Path $Out "$pkg.zip"
        $dir = Join-Path $Out $pkg
        Say "Downloading Node $ver ($dlArch)"
        Invoke-WebRequest -Uri "https://nodejs.org/dist/$ver/$pkg.zip" -OutFile $zip -UseBasicParsing
        if (Test-Path $dir) { Remove-Item $dir -Recurse -Force }
        Expand-Archive -Path $zip -DestinationPath $Out -Force
        $exe = Join-Path $dir 'node.exe'
        if (-not (Test-Path $exe)) { throw "node.exe missing inside $pkg.zip" }
        Remove-Item $zip -Force
        return $exe
    } catch {
        Warn "Auto download failed: $_"
        return ''
    }
}

if ([string]::IsNullOrWhiteSpace($Node)) {
    $cmd = Get-Command node -ErrorAction SilentlyContinue
    if ($cmd) { $Node = $cmd.Source }
}
if ($Node -and (Test-Path $Node)) {
    $foundVer = (& $Node -v).Trim()
    if ([int]($foundVer -replace '^v(\d+).*', '$1') -lt 24) {
        Warn "Found $foundVer, upstream requires Node >= 24; downloading official v24"
        $Node = Get-Node24
    }
} else {
    Warn 'No node.exe on PATH; downloading official Node v24'
    $Node = Get-Node24
}
if (-not $Node -or -not (Test-Path $Node)) { Die 'node.exe unavailable; pass -Node C:\path\to\node-v24\node.exe' }

$RuntimeDir = Join-Path $Out 'runtime\node'
if (-not (Test-Path $RuntimeDir)) { New-Item -ItemType Directory -Path $RuntimeDir -Force | Out-Null }
Copy-Item $Node (Join-Path $RuntimeDir 'node.exe') -Force
$NodeVer = & (Join-Path $RuntimeDir 'node.exe') -v
Say "Bundled node: $NodeVer ($Node)"
if ([int]($NodeVer -replace '^v(\d+).*', '$1') -lt 24) {
    Warn "Upstream requires Node >= 24, $NodeVer may fail with patchright"
}

# ---------------------------------------------------------------- icon
if (-not (Test-Path (Join-Path $Root 'assets\icon.ico'))) {
    Say 'Generating icons'
    & $Py (Join-Path $ScriptDir 'make_icons.py')
}

# ---------------------------------------------------------------- PyInstaller
Say 'Building GUI with PyInstaller'
$Pyi = Join-Path $Out 'pyi'
if (Test-Path $Pyi) {
    $Old = Join-Path $Out ("pyi." + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    Move-Item $Pyi $Old
    Write-Host "    previous output moved to $Old"
}
$Work = Join-Path $Out 'work'
if (Test-Path $Work) {
    Move-Item $Work (Join-Path $Out ("work." + (Get-Date -Format 'yyyyMMdd-HHmmss')))
}

& $Py -m PyInstaller (Join-Path $ScriptDir 'mrs.spec') `
    --distpath $Pyi `
    --workpath $Work `
    --noconfirm `
    --log-level WARN
if ($LASTEXITCODE -ne 0) { Die 'PyInstaller failed' }

$Built = Join-Path $Pyi $AppName
if (-not (Test-Path (Join-Path $Built "$AppName.exe"))) { Die "$AppName.exe not produced" }

# ---------------------------------------------------------------- assemble
Say 'Assembling portable folder'
$Stage = Join-Path $Out "${AppName}-${Version}-win-${Arch}"
if (Test-Path $Stage) { Move-Item $Stage (Join-Path $Out ("stage." + (Get-Date -Format 'yyyyMMdd-HHmmss'))) }
New-Item -ItemType Directory -Path $Stage -Force | Out-Null

Copy-Item (Join-Path $Built '*') $Stage -Recurse -Force
Copy-Item (Join-Path $Root 'dist') $Stage -Recurse -Force
Copy-Item (Join-Path $Out 'runtime') $Stage -Recurse -Force
Copy-Item (Join-Path $Root 'config.example.json') $Stage -Force
if (Test-Path (Join-Path $Root 'LICENSE')) { Copy-Item (Join-Path $Root 'LICENSE') $Stage -Force }
Copy-Item (Join-Path $Root 'package.json') $Stage -Force

# runtime-only packages: skip compiler / formatter / linter
Say 'Trimming node_modules'
$Skip = @('typescript', 'prettier', 'eslint', '@eslint', 'eslint-config-prettier',
          'typescript-eslint', '@typescript-eslint', '@types', 'globals', 'rimraf', '.bin')
$Dest = Join-Path $Stage 'node_modules'
New-Item -ItemType Directory -Path $Dest -Force | Out-Null
$Src = Join-Path $Root 'node_modules'
Get-ChildItem $Src -Force | Where-Object { $Skip -notcontains $_.Name } | ForEach-Object {
    Copy-Item $_.FullName (Join-Path $Dest $_.Name) -Recurse -Force
}

if ($WithChromium) {
    Say 'Pre-downloading bundled Chromium into the app folder'
    $env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $Stage 'ms-playwright'
    & (Join-Path $Stage 'runtime\node\node.exe') (Join-Path $Stage 'node_modules\patchright\cli.js') install chromium
    if ($LASTEXITCODE -ne 0) { Die 'Bundled Chromium download failed' }
    Remove-Item Env:\PLAYWRIGHT_BROWSERS_PATH
}

# ---------------------------------------------------------------- verify
Say 'Smoke test (self-check, no window)'
$env:MRS_SELFTEST = '1'
& (Join-Path $Stage "$AppName.exe") | Write-Host
if ($LASTEXITCODE -ne 0) { Die 'Packaged self-check failed' }
Remove-Item Env:\MRS_SELFTEST

# ---------------------------------------------------------------- zip
$SizeMB = [math]::Round(((Get-ChildItem $Stage -Recurse | Measure-Object -Property Length -Sum).Sum / 1MB), 0)
Say "Folder size ${SizeMB} MB"

$Zip = Join-Path $Out "${AppName}-${Version}-win-${Arch}.zip"
Say 'Compressing zip (UTF-8 safe)'
if (Test-Path $Zip) { Remove-Item $Zip -Force }
# Compress-Archive 会用系统 ANSI 编码写中文名且不置 UTF-8 标记，改用 Python zipfile
& $Py (Join-Path $ScriptDir 'make_zip.py') $Stage $Zip
if ($LASTEXITCODE -ne 0) { Die 'zip packaging failed' }

Say 'Done'
Write-Host "  folder: $Stage"
Write-Host "  zip   : $Zip"
Write-Host ''
Write-Host 'Next steps:'
Write-Host "  1) run: $Stage\$AppName.exe"
Write-Host "  2) data dir (accounts/config/sessions): %LOCALAPPDATA%\$AppName"
Write-Host '  3) if Windows SmartScreen warns, choose "More info -> Run anyway"'
