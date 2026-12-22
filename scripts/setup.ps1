# setup.ps1 — 一键准备 s3scope 运行环境（开发机/公司电脑通用）
# 前提：已安装 conda（Anaconda/Miniconda）与 Node.js 18+

param(
    [string]$EnvName = "s3scope",
    [string]$PythonVersion = "3.11"
)

$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

Write-Host "== 1. conda 环境 =="
$exists = conda env list | Select-String $EnvName
if ($exists) {
    Write-Host "环境 $EnvName 已存在，跳过创建"
} else {
    conda create -n $EnvName python=$PythonVersion -y
}

Write-Host "== 2. Python 依赖 =="
conda run -n $EnvName pip install -r requirements.txt

Write-Host "== 3. 前端构建 =="
Push-Location web
npm install
npm run build
Pop-Location

Write-Host ""
Write-Host "完成。启动："
Write-Host "  conda activate $EnvName"
Write-Host "  python -m server        # 浏览器打开 http://127.0.0.1:8000"
Write-Host "首次扫描： python cli.py scan https://<tenant>.sharepoint.com/sites/<site>"
