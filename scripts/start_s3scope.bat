@echo off
chcp 65001 >nul
setlocal

set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"

set "S3SCOPE_HOME=%APP_DIR%"
set "PYTHONUTF8=1"
set "PYTHONNOUSERSITE=1"

set "PY_EXE=%APP_DIR%\python\python.exe"
if not exist "%PY_EXE%" (
    echo [INFO] 未找到内置 python\python.exe，尝试使用系统 Python...
    set "PY_EXE=python"
)

echo ============================================================
echo   s3scope — SharePoint / OneNote 权限治理平台（绿色便携版）
echo ============================================================
echo   数据目录: %S3SCOPE_HOME%\data
echo   日志目录: %S3SCOPE_HOME%\output\logs\server.log
echo   提示: 请保持本窗口打开；关闭窗口即停止服务。
echo ============================================================
echo.

cd /d "%APP_DIR%"
"%PY_EXE%" -m server %*
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo [ERROR] s3scope 启动或运行异常（退出码: %EXIT_CODE%）。
    echo         请查看日志文件: %S3SCOPE_HOME%\output\logs\server.log
    pause
)

endlocal
exit /b %EXIT_CODE%
