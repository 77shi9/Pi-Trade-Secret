# uninstall_schedule.ps1 — remove the weekly s3scope scan task

param(
    [string]$TaskName = "s3scope weekly scan"
)

schtasks /Delete /TN "$TaskName" /F
if ($LASTEXITCODE -eq 0) { Write-Output "任务已删除: $TaskName" }
