# install_schedule.ps1 — register the weekly s3scope scan task (admin not required)
# Default: every Monday 07:00. Edit $TaskTime/$TaskDay below if needed.

param(
    [string]$RepoDir = "C:\Python_Projects\Pi\Pi-Trade-Secret",
    [string]$TaskName = "s3scope weekly scan",
    [string]$TaskDay = "MON",
    [string]$TaskTime = "07:00"
)

$scriptPath = Join-Path $RepoDir "scripts\weekly_scan.ps1"
if (-not (Test-Path $scriptPath)) {
    Write-Error "weekly_scan.ps1 not found at $scriptPath"
    exit 1
}

# re-register (idempotent)
schtasks /Delete /TN "$TaskName" /F 2>$null

schtasks /Create `
    /TN "$TaskName" `
    /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`"" `
    /SC WEEKLY /D $TaskDay /ST $TaskTime `
    /F

if ($LASTEXITCODE -eq 0) {
    Write-Output "任务已注册: '$TaskName'  每周$TaskDay $TaskTime"
    Write-Output "立即手动测试一次:"
    Write-Output "  schtasks /Run /TN `"$TaskName`""
    Write-Output "查看日志: $RepoDir\output\weekly\"
    Write-Output "删除任务: schtasks /Delete /TN `"$TaskName`" /F"
} else {
    Write-Error "schtasks /Create failed (exit $LASTEXITCODE)"
}
