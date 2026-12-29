# Round 63 — 绿色版前置优化：统一路径管理、启动器体验升级与轮转日志落盘

## 本轮做了什么

按「先优化、实测确认后再打包」原则，完成了绿色版打包前的全部 3 项核心前置优化（暂未生成打包脚本，待你实测通过后进入打包）：

| 模块 | 优化内容 |
| --- | --- |
| **`core/paths.py`**（新增） | 统一管理项目路径，将只读资源目录（`resource_root()` / `web_dist_dir()`）与可写运行目录（`data_root()` / `default_db_path()` / `default_cache_path()` / `logs_dir()`）解耦；同时兼容源码运行、Embeddable Python 绿色目录与 PyInstaller 冻结运行，并支持 `S3SCOPE_HOME` / `S3SCOPE_DB_PATH` / `S3SCOPE_CACHE_PATH` 环境变量覆盖。 |
| **`core/auth.py` & `server/app.py`** | 接入 `core/paths.py`，移除分散的 `Path(__file__).resolve().parents[1]` 硬编码路径推导。 |
| **`server/__main__.py`** | 1) **端口占用自动避让**：`pick_available_port()` 在首选端口（默认 8000）被占用时自动顺延探测 `8001–8010`，全占用时输出清晰中文提示；<br>2) **服务就绪后自动开浏览器**：后台线程检测本地端口可连接后再自动打开 `http://127.0.0.1:<port>/`（支持 `--no-browser` 或 `S3SCOPE_NO_BROWSER=1` 关闭）；<br>3) **轮转文件日志落盘**：新增 `setup_logging()` 与 `build_uvicorn_log_config()`，将 `uvicorn` / `uvicorn.error` / `uvicorn.access` / `s3scope` 日志同步写入 `output/logs/server.log`（单文件 5 MB × 保留 5 份，UTF-8 编码）。 |
| **`tests/test_portable_runtime.py`**（新增） | 新增 4 项离线单元测试，覆盖环境变量覆盖、冻结模式下只读/可写路径分离、本地端口占用自动避让及轮转日志配置验证。 |

---

## 需要你（公司电脑 / 本机验证）

请依次执行以下验证，并将结果粘贴到下方「用户回复区」：

### 1. 全量单元测试（预计 191 项）

```powershell
# 公司电脑（ts-governance 环境）：
conda activate ts-governance
git pull
python -m unittest discover -s tests -v
```

*(本机 `D:\TS-Project\s3scope` 可执行：`& "D:\Anaconda\envs\s3scope\python.exe" -m unittest discover -s tests -v`)*

### 2. 启动器实测（自动开浏览器 + 端口避让 + 日志落盘）

```powershell
# 窗口 1：正常启动，确认自动打开浏览器访问 http://127.0.0.1:8000/
python -m server

# 窗口 2（可选）：在窗口 1 未关闭时再启动一次，确认自动切换到 8001 端口且不闪退
python -m server --no-browser
```

确认以下 4 项：
1. 全部 **191 / 191** 项单元测试通过（`OK`）。
2. `python -m server` 启动后自动弹出浏览器打开 Web 控制台首页（不再是 `/docs`）。
3. 8000 端口被占时，第二个实例自动切到 8001 端口并给出中文提示。
4. `output\logs\server.log` 自动生成，且记录了正常的中文/访问日志。

验证通过后告诉我，我们即可进入第 4 步：编写一键绿色打包脚本（`scripts/build_portable.ps1` + `启动s3scope.bat`）。

---

## 用户回复区

（请在此粘贴命令输出或反馈结果）
