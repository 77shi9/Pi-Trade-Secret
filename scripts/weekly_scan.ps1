# weekly_scan.ps1 — s3scope weekly governance scan job
# Called by the Windows scheduled task (see install_schedule.ps1).
# Runs: full scan -> snapshot (append-only) -> prune old snapshots -> compliance check -> optional notify.
# Logs to output\weekly\<timestamp>.log and keeps the newest 26 logs.

param(
    [string]$SiteUrl = $env:S3SCOPE_SITE_URL,
    [string]$RepoDir = (Split-Path -Parent $PSScriptRoot),
    [string]$Python  = $(if ($env:S3SCOPE_PYTHON) { $env:S3SCOPE_PYTHON } else { "python" }),
    [int]$KeepSnapshots = 26
)

$ErrorActionPreference = "Continue"
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$logDir = Join-Path $RepoDir "output\weekly"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logFile = Join-Path $logDir "weekly_$stamp.log"

function Log([string]$msg) {
    $line = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg
    Write-Output $line
    Add-Content -Path $logFile -Value $line -Encoding UTF8
}

Set-Location $RepoDir
Log "=== s3scope weekly scan start ==="
Log "repo: $RepoDir"
Log "python: $Python"

if ([string]::IsNullOrWhiteSpace($SiteUrl)) {
    Log "ERROR: SiteUrl is empty. Pass -SiteUrl or set S3SCOPE_SITE_URL environment variable."
    exit 2
}
Log "site: $SiteUrl"

# 1. full scan (authoritative baseline; auto-prunes stale rows on success)
& $Python (Join-Path $RepoDir "cli.py") scan $SiteUrl *>> $logFile
$scanExit = $LASTEXITCODE
Log "scan exit code: $scanExit"

if ($scanExit -eq 0) {
    # 2. snapshot the baseline (append-only; skipped content stays in DB)
    & $Python (Join-Path $RepoDir "cli.py") snapshot create --trigger "weekly auto" *>> $logFile
    Log "snapshot exit code: $LASTEXITCODE"

    # 3. prune old snapshots (keep a year of weekly points)
    & $Python (Join-Path $RepoDir "cli.py") prune --snapshots-only --keep-snapshots $KeepSnapshots *>> $logFile
    Log "prune exit code: $LASTEXITCODE"

    # 4. whitelist compliance check: all enabled zones, baseline mode;
    #    findings land in the web UI — no manual button press needed anymore
    & $Python (Join-Path $RepoDir "cli.py") zone check *>> $logFile
    Log "whitelist compliance check exit code: $LASTEXITCODE"

    # 4.5 optional high-risk notification (Teams Webhook / SMTP Email via env vars)
    if ($env:S3SCOPE_TEAMS_WEBHOOK -or $env:S3SCOPE_SMTP_HOST) {
        & $Python (Join-Path $RepoDir "cli.py") notify --only-new *>> $logFile
        Log "notify exit code: $LASTEXITCODE"
    } else {
        Log "notify skipped (no S3SCOPE_TEAMS_WEBHOOK or S3SCOPE_SMTP_HOST configured)"
    }
} else {
    Log "scan failed (exit $scanExit); skipping snapshot, prune, compliance check, and notify."
}

# 5. keep the newest 26 log files
$logFiles = Get-ChildItem $logDir -Filter "weekly_*.log" |
    Sort-Object LastWriteTime -Descending
if ($logFiles.Count -gt 26) {
    $logFiles | Select-Object -Skip 26 | Remove-Item -Force
    Log ("removed {0} old logs" -f ($logFiles.Count - 26))
}

if ($scanExit -eq 0) {
    Log "=== weekly scan OK ==="
    exit 0
} else {
    Log "=== weekly scan FAILED (exit $scanExit, see above) ==="
    exit $scanExit
}
