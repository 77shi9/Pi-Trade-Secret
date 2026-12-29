# build_portable.ps1 - Build a self-contained Windows portable bundle of s3scope
#
# Usage 1 (100% offline, default - bundles your verified conda/venv environment):
#   powershell -ExecutionPolicy Bypass -File .\scripts\build_portable.ps1
#   powershell -ExecutionPolicy Bypass -File .\scripts\build_portable.ps1 -PythonEnvDir "D:\Anaconda\envs\s3scope"
#
# Usage 2 (lightweight Embeddable Python - pass a locally downloaded embeddable zip):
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
    Step "Building Vue frontend (web/dist)"
    Push-Location $WebDir
    try {
        & npm run build
        if ($LASTEXITCODE -ne 0) { throw "npm run build failed (exit $LASTEXITCODE)" }
    } finally {
        Pop-Location
    }
}
if (-not (Test-Path (Join-Path $WebDist "index.html"))) {
    throw "web\dist\index.html not found. Run npm run build or omit -SkipWebBuild."
}

# 2. Clean staging directory
Step "Preparing portable directory: $BundleDir"
if (Test-Path $BundleDir) {
    Remove-Item -Path $BundleDir -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $BundleDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $BundleDir "data") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $BundleDir "output\logs") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $BundleDir "backups") | Out-Null

# 3. Copy clean runtime Python packages & frontend dist
Step "Copying backend code, frontend dist, launcher, and usage guide"
$CodeDirs = @("core", "scan", "query", "compliance", "remediate", "store", "server")
foreach ($d in $CodeDirs) {
    $src = Join-Path $RepoDir $d
    $dst = Join-Path $BundleDir $d
    & robocopy $src $dst /E /XD "__pycache__" ".pytest_cache" /XF "*.pyc" "*.pyo" /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed for $d (exit $LASTEXITCODE)" }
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
if ($LASTEXITCODE -ge 8) { throw "robocopy failed for web\dist (exit $LASTEXITCODE)" }

Copy-Item -Path (Join-Path $RepoDir "scripts\start_s3scope.bat") `
          -Destination (Join-Path $BundleDir "Start-s3scope.bat") -Force

$UsageTemplate = Join-Path $RepoDir "scripts\PORTABLE_USAGE.txt"
if (Test-Path $UsageTemplate) {
    Copy-Item -Path $UsageTemplate `
              -Destination (Join-Path $BundleDir "README_PORTABLE.txt") -Force
}

# 4. Bundle Python runtime
if ($Mode -eq "embed") {
    Step "Bundling local Embeddable Python and installing runtime dependencies"
    if ([string]::IsNullOrWhiteSpace($EmbedZip) -or (-not (Test-Path $EmbedZip))) {
        throw "embed mode requires -EmbedZip pointing to a downloaded Windows embeddable zip, or use default -Mode env."
    }

    New-Item -ItemType Directory -Force -Path $PythonDest | Out-Null
    Expand-Archive -Path $EmbedZip -DestinationPath $PythonDest -Force

    # Configure python3XX._pth so bundled python finds app root (..) and Lib\site-packages
    $PthFile = Get-ChildItem -Path $PythonDest -Filter "python*._pth" | Select-Object -First 1
    if (-not $PthFile) { throw "python*._pth not found under $PythonDest" }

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

    Write-Host "Running: $HostPython $($pipArgs -join ' ')"
    & $HostPython @pipArgs
    if ($LASTEXITCODE -ne 0) {
        throw "pip install failed (exit $LASTEXITCODE). For offline builds, use -Mode env or provide -WheelDir."
    }
} else {
    Step "Offline mode: copying local verified Python environment"
    if ([string]::IsNullOrWhiteSpace($PythonEnvDir)) {
        if ($env:CONDA_PREFIX) {
            $PythonEnvDir = $env:CONDA_PREFIX
        } else {
            $cmd = Get-Command $HostPython -ErrorAction Stop
            $PythonEnvDir = Split-Path -Parent $cmd.Source
        }
    }

    # Guard against accidentally copying an entire Anaconda/Miniconda base root
    $hasEnvsDir = Test-Path (Join-Path $PythonEnvDir "envs")
    if ($hasEnvsDir -and ($PythonEnvDir -notmatch '\\envs\\')) {
        $autoPicked = $null
        foreach ($candName in @("ts-governance", "s3scope")) {
            $candPath = Join-Path (Join-Path $PythonEnvDir "envs") $candName
            if (Test-Path (Join-Path $candPath "python.exe")) {
                $autoPicked = $candPath
                break
            }
        }
        if ($autoPicked) {
            Write-Host "[INFO] Detected Conda base root ($PythonEnvDir); auto-selected env: $autoPicked" -ForegroundColor Yellow
            $PythonEnvDir = $autoPicked
        } else {
            $avail = Get-ChildItem (Join-Path $PythonEnvDir "envs") -Directory -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }
            $availList = if ($avail) { $avail -join ", " } else { "(none found)" }
            throw "Refusing to copy Conda base root ($PythonEnvDir). Pass -PythonEnvDir pointing to a dedicated env. Found envs: $availList"
        }
    }

    if (-not (Test-Path (Join-Path $PythonEnvDir "python.exe"))) {
        throw "python.exe not found under $PythonEnvDir. Activate your conda env or pass -PythonEnvDir."
    }
    Write-Host "Source env: $PythonEnvDir"
    Write-Host "Copying Python env with robocopy /MT:8 (typically 30-90s, please wait)..."
    & robocopy $PythonEnvDir $PythonDest /E /MT:8 /XD "__pycache__" ".pytest_cache" "share\doc" "envs" "pkgs" /XF "*.pyc" "*.pyo" "*.pdb" /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed while copying Python env (exit $LASTEXITCODE)" }
}

# 5. Self-contained import smoke test using the bundled python.exe
Step "Running portable Python import smoke check"
$BundledPy = Join-Path $PythonDest "python.exe"
if (-not (Test-Path $BundledPy)) {
    throw "Bundled python.exe not found: $BundledPy"
}

$prevHome = $env:S3SCOPE_HOME
$prevNoUserSite = $env:PYTHONNOUSERSITE
$env:S3SCOPE_HOME = $BundleDir
$env:PYTHONNOUSERSITE = "1"
Push-Location $BundleDir
try {
    & $BundledPy -c "import fastapi, uvicorn, msal, httpx, openpyxl, pandas, server.app, core.paths; assert core.paths.web_dist_dir().joinpath('index.html').is_file(); print('PORTABLE_SMOKE_OK')"
    if ($LASTEXITCODE -ne 0) {
        throw "Portable Python smoke check failed (exit $LASTEXITCODE)"
    }
} finally {
    Pop-Location
    $env:S3SCOPE_HOME = $prevHome
    $env:PYTHONNOUSERSITE = $prevNoUserSite
}

# 6. Compress into portable zip
if (-not $NoZip) {
    Step "Compressing portable bundle to $ZipPath"
    if (Test-Path $ZipPath) { Remove-Item -Path $ZipPath -Force }
    Compress-Archive -Path $BundleDir -DestinationPath $ZipPath -CompressionLevel Optimal
    $sizeMb = [math]::Round((Get-Item $ZipPath).Length / 1MB, 1)
    Write-Host ""
    Write-Host "[OK] Portable build complete!" -ForegroundColor Green
    Write-Host "     Staged dir : $BundleDir"
    Write-Host "     Output zip : $ZipPath ($sizeMb MB)"
} else {
    Write-Host ""
    Write-Host "[OK] Portable directory staged (zip skipped): $BundleDir" -ForegroundColor Green
}
