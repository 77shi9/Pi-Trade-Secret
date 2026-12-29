# build_portable.ps1 — Build a self-contained Windows portable (绿色免安装) bundle of s3scope
#
# Usage 1 (100% offline, default — bundles your verified conda/venv environment):
#   powershell -ExecutionPolicy Bypass -File .\scripts\build_portable.ps1
#   powershell -ExecutionPolicy Bypass -File .\scripts\build_portable.ps1 -PythonEnvDir "D:\Anaconda\envs\s3scope"
#
# Usage 2 (lightweight Embeddable Python — pass a locally downloaded embeddable zip):
#   powershell -ExecutionPolicy Bypass -File .\scripts\build_portable.ps1 -Mode embed -EmbedZip "C:\Downloads\python-3.11.9-embed-amd64.zip"
#
# Optional flags:
#   -Version "v22.8"          Custom release label for the zip filename
#   -SkipWebBuild             Reuse existing web\dist without running npm run build
#   -WheelDir "<dir>"         Install wheels offline via --no-index --find-links (embed mode)
#   -NoZip                    Skip Compress-Archive and leave staged folder only

param(
    [string]$Version = "",
    [ValidateSet("env", "embed")]
    [string]$Mode = "env",
    [string]$PythonEnvDir = "",
    [string]$EmbedZip = "",
    [string]$EmbedPythonVersion = "3.11.9",
    [string]$WheelDir = "",
    [string]$HostPython = "python",
    [switch]$SkipWebBuild,
    [switch]$NoZip
)

$ErrorActionPreference = "Stop"

$RepoDir = (Split-Path -Parent $PSScriptRoot)
Set-Location $RepoDir

if ([string]::IsNullOrWhiteSpace($Version)) {
    try {
        $gitTag = (& git describe --tags --always 2>$null | Select-Object -First 1).Trim()
        if ($gitTag) { $Version = $gitTag } else { $Version = Get-Date -Format "yyyyMMdd" }
    } catch {
        $Version = Get-Date -Format "yyyyMMdd"
    }
}

$DistRoot   = Join-Path $RepoDir "dist"
$StageRoot  = Join-Path $DistRoot "portable"
$BundleDir  = Join-Path $StageRoot "s3scope-portable"
$PythonDest = Join-Path $BundleDir "python"
$ZipPath    = Join-Path $DistRoot "s3scope-portable-$Version.zip"

function Step([string]$msg) {
    Write-Host ""
    Write-Host "==> $msg" -ForegroundColor Cyan
}

# 1. Build Vue frontend
$WebDir  = Join-Path $RepoDir "web"
$WebDist = Join-Path $WebDir "dist"
if (-not $SkipWebBuild) {
    Step "构建前端生产包 (web/dist)"
    Push-Location $WebDir
    try {
        & npm run build
        if ($LASTEXITCODE -ne 0) { throw "npm run build failed (exit $LASTEXITCODE)" }
    } finally {
        Pop-Location
    }
}
if (-not (Test-Path (Join-Path $WebDist "index.html"))) {
    throw "未找到 web\dist\index.html，请先构建前端或去掉 -SkipWebBuild。"
}

# 2. Clean staging directory
Step "初始化绿色版目录: $BundleDir"
if (Test-Path $BundleDir) {
    Remove-Item -Path $BundleDir -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $BundleDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $BundleDir "data") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $BundleDir "output\logs") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $BundleDir "backups") | Out-Null

# 3. Copy clean runtime Python packages & frontend dist
Step "复制后端代码、前端产物与启动脚本"
$CodeDirs = @("core", "scan", "query", "compliance", "remediate", "store", "server")
foreach ($d in $CodeDirs) {
    $src = Join-Path $RepoDir $d
    $dst = Join-Path $BundleDir $d
    & robocopy $src $dst /E /XD "__pycache__" ".pytest_cache" /XF "*.pyc" "*.pyo" /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy 复制 $d 失败 (exit $LASTEXITCODE)" }
}

foreach ($f in @("cli.py", "README.md", "requirements.txt")) {
    $srcFile = Join-Path $RepoDir $f
    if (Test-Path $srcFile) {
        Copy-Item -Path $srcFile -Destination $BundleDir -Force
    }
}

$UserGuide = Join-Path $RepoDir "docs\USER_GUIDE.md"
if (Test-Path $UserGuide) {
    $docsDest = Join-Path $BundleDir "docs"
    New-Item -ItemType Directory -Force -Path $docsDest | Out-Null
    Copy-Item -Path $UserGuide -Destination $docsDest -Force
}

$WebDistDest = Join-Path $BundleDir "web\dist"
& robocopy $WebDist $WebDistDest /E /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy 复制 web\dist 失败 (exit $LASTEXITCODE)" }

Copy-Item -Path (Join-Path $RepoDir "scripts\start_s3scope.bat") `
          -Destination (Join-Path $BundleDir "启动s3scope.bat") -Force

$UsageText = @"
s3scope 绿色便携版使用说明（$Version）
======================================

1. 快速启动
   直接双击「启动s3scope.bat」即可。
   - 程序会自动检测端口（默认 8000，被占用时自动顺延至 8001–8010）。
   - 服务就绪后会自动用默认浏览器打开管理界面。
   - 请保持黑色命令行窗口打开；关闭窗口即停止服务。

2. 数据与日志位置（均位于当前文件夹内，整包拷贝即可迁移）
   - 数据库文件：data\governance.sqlite3
   - 登录缓存  ：.cache\msal_cache.bin
   - 运行日志  ：output\logs\server.log（单文件 5MB 自动轮转，保留 5 份）
   - 备份目录  ：backups\

3. 常用启动参数（可在 PowerShell 中传入）
   - 指定端口      ：.\启动s3scope.bat --port 8080
   - 不自动开浏览器：.\启动s3scope.bat --no-browser
   - 指定数据库路径：.\启动s3scope.bat --db D:\path\to\governance.sqlite3

4. 常见问题
   - 首次扫描或实时核查会弹出 Microsoft 登录窗口，登录完成后自动缓存令牌。
   - 若遇到异常，请将 output\logs\server.log 发给管理员排查。
"@
Set-Content -Path (Join-Path $BundleDir "使用说明.txt") -Value $UsageText -Encoding UTF8

# 4. Bundle Python runtime
if ($Mode -eq "embed") {
    Step "使用本地 Embeddable Python 包并安装运行依赖"
    if ([string]::IsNullOrWhiteSpace($EmbedZip) -or (-not (Test-Path $EmbedZip))) {
        throw "embed 模式请通过 -EmbedZip 指定已下载的 Windows embeddable zip 文件路径；或改用默认 -Mode env 纯离线打包当前环境。"
    }

    New-Item -ItemType Directory -Force -Path $PythonDest | Out-Null
    Expand-Archive -Path $EmbedZip -DestinationPath $PythonDest -Force

    # Configure python3XX._pth so bundled python finds app root (..) and Lib\site-packages
    $PthFile = Get-ChildItem -Path $PythonDest -Filter "python*._pth" | Select-Object -First 1
    if (-not $PthFile) { throw "未在 $PythonDest 中找到 python*._pth" }

    $pthLines = Get-Content -Path $PthFile.FullName | ForEach-Object {
        if ($_ -match '^\s*#\s*import\s+site\s*$') { "import site" } else { $_ }
    }
    $extraEntries = @("..", "Lib\site-packages")
    $finalPth = @()
    foreach ($line in $pthLines) {
        if ($line -eq "import site") {
            foreach ($entry in $extraEntries) {
                if ($finalPth -notcontains $entry -and $pthLines -notcontains $entry) {
                    $finalPth += $entry
                }
            }
        }
        $finalPth += $line
    }
    Set-Content -Path $PthFile.FullName -Value $finalPth -Encoding ASCII

    $CacheDir = Join-Path $DistRoot "cache"
    New-Item -ItemType Directory -Force -Path $CacheDir | Out-Null
    $RuntimeReq = Join-Path $CacheDir "requirements.runtime.txt"
    $reqLines = Get-Content (Join-Path $RepoDir "requirements.txt") | ForEach-Object {
        $clean = ($_ -replace '#.*$', '').Trim()
        if ($clean -and ($clean -notmatch '^pyflakes\b')) { $clean }
    }
    Set-Content -Path $RuntimeReq -Value $reqLines -Encoding UTF8

    $SitePackages = Join-Path $PythonDest "Lib\site-packages"
    New-Item -ItemType Directory -Force -Path $SitePackages | Out-Null

    $pyMinor = ($EmbedPythonVersion.Split('.')[0..1] -join '.')
    $pipArgs = @(
        "-m", "pip", "install",
        "-r", $RuntimeReq,
        "--target", $SitePackages,
        "--platform", "win_amd64",
        "--python-version", $pyMinor,
        "--only-binary=:all:",
        "--upgrade"
    )
    if (-not [string]::IsNullOrWhiteSpace($WheelDir)) {
        $pipArgs += @("--no-index", "--find-links", $WheelDir)
    }

    Write-Host "运行: $HostPython $($pipArgs -join ' ')"
    & $HostPython @pipArgs
    if ($LASTEXITCODE -ne 0) {
        throw "pip 安装绿色版依赖失败 (exit $LASTEXITCODE)。若处于离线环境，请改用 -Mode env 或提供 -WheelDir。"
    }
} else {
    Step "纯离线模式：复制本地已验证 Python 环境到绿色包"
    if ([string]::IsNullOrWhiteSpace($PythonEnvDir)) {
        if ($env:CONDA_PREFIX) {
            $PythonEnvDir = $env:CONDA_PREFIX
        } else {
            $cmd = Get-Command $HostPython -ErrorAction Stop
            $PythonEnvDir = Split-Path -Parent $cmd.Source
        }
    }
    if (-not (Test-Path (Join-Path $PythonEnvDir "python.exe"))) {
        throw "在 $PythonEnvDir 下未找到 python.exe，请先 conda activate s3scope/ts-governance 或通过 -PythonEnvDir 指定环境目录。"
    }
    Write-Host "源环境: $PythonEnvDir"
    & robocopy $PythonEnvDir $PythonDest /E /XD "__pycache__" ".pytest_cache" "share\doc" /XF "*.pyc" "*.pyo" "*.pdb" /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy 复制 Python 环境失败 (exit $LASTEXITCODE)" }
}

# 5. Self-contained import smoke test using the bundled python.exe
Step "自检绿色版内置 Python 导入"
$BundledPy = Join-Path $PythonDest "python.exe"
if (-not (Test-Path $BundledPy)) {
    throw "未找到绿色版内置 python.exe: $BundledPy"
}

$prevHome = $env:S3SCOPE_HOME
$prevNoUserSite = $env:PYTHONNOUSERSITE
$env:S3SCOPE_HOME = $BundleDir
$env:PYTHONNOUSERSITE = "1"
Push-Location $BundleDir
try {
    & $BundledPy -c "import fastapi, uvicorn, msal, httpx, openpyxl, pandas, server.app, core.paths; assert core.paths.web_dist_dir().joinpath('index.html').is_file(); print('PORTABLE_SMOKE_OK')"
    if ($LASTEXITCODE -ne 0) {
        throw "绿色版内置 Python 导入自检失败 (exit $LASTEXITCODE)"
    }
} finally {
    Pop-Location
    $env:S3SCOPE_HOME = $prevHome
    $env:PYTHONNOUSERSITE = $prevNoUserSite
}

# 6. Compress into portable zip
if (-not $NoZip) {
    Step "打包压缩为 $ZipPath"
    if (Test-Path $ZipPath) { Remove-Item -Path $ZipPath -Force }
    Compress-Archive -Path $BundleDir -DestinationPath $ZipPath -CompressionLevel Optimal
    $sizeMb = [math]::Round((Get-Item $ZipPath).Length / 1MB, 1)
    Write-Host ""
    Write-Host "[OK] 绿色版打包完成！" -ForegroundColor Green
    Write-Host "     解压目录 : $BundleDir"
    Write-Host "     分发压缩包: $ZipPath ($sizeMb MB)"
} else {
    Write-Host ""
    Write-Host "[OK] 绿色版目录构建完成（已跳过 zip 压缩）：$BundleDir" -ForegroundColor Green
}
