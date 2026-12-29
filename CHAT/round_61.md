# Round 61 — 启动报错修复 + P0/P1/P2 全栈加固与 Bug 排查修复

## 本轮做了什么

针对 Round 60 反馈的 `python -m server` 启动报错，以及 P0 / P1 / P2 质量加固与全仓排查，完成以下改动：

| 阶段 / 模块 | 改动与修复内容 |
| --- | --- |
| **启动报错修复** (`server/app.py`) | 修复 `open_db` 错误导入（改为 `connect, init_schema`）、修复 `ScanRegistry(db)` 参数错误（改为无参 `ScanRegistry()`）、恢复完整 `create_app(db_path, default_site_url=None, *, scan_client=None, apply_client=None)` 签名及 5 项 `app.state` 属性，并移除 import 阶段的 `app = create_app()` 副作用。 |
| **P0 内网离线与接口健壮性** (`web/build/plugins.ts`, `server/app.py`, `web/src/api/governance.js`) | 移除 `vitePluginFakeServer` 与外部 `VITE_CDN` 注入，保证纯内网离线构建；将根路径 `StaticFiles` 替换为防路径穿越的 `serve_spa`（未知 `/api/*` 返回 404 JSON，SPA 路由回退 `index.html`）；为前端 `api()` 封装 `AbortController` 超时控制（默认 60s，可按接口覆盖）、FastAPI `detail` 解析与 `204 No Content` 处理。 |
| **P1 API 回归测试** (`tests/test_server_api.py`) | 新增 `EmptyDatabaseAndRouterRegressionTest`，覆盖空库下 `/api/overview`、`/api/scans`、`/api/timeline`、`/api/compliance/summary` 响应结构、4 个拆分路由的 `200/400/404` 映射、`/api/*` SPA 隔离、OneNote 批量导入（`added/skipped/failed`）及多收件人链接单人移除接口。 |
| **P1 前端大组件解耦** (`web/src/components/governance/`, `Compliance.vue`, `NoteLink.vue`, `Console.vue`) | 提取 5 个独立弹窗/抽屉子组件：`ZoneEditorDialog.vue`、`FindingActionDrawer.vue`、`BatchImportDialog.vue`、`LinkAccessDialog.vue`、`PlanPreviewPanel.vue`，大幅缩减 3 个核心页面体积并隔离弹窗状态。 |
| **P2 运维与体验增强** (`server/state.py`, `scripts/weekly_scan.ps1`, `Members.vue`, `FileMatrix.vue`, `Compliance.vue`) | `ScanRegistry` 增加 `max_jobs=20` 有界历史淘汰（绝不淘汰运行中任务）；`weekly_scan.ps1` 增加扫描前 WAL 安全在线热备（`sqlite3.Connection.backup()`）与保留轮转（`-KeepBackups 8`）；3 个核心治理页补齐表格/详情 `v-loading` 状态与 URL query 筛选条件持久化。 |
| **全仓排查 Bug 修复** (`Compliance.vue`, `Members.vue`, `tests/test_auth_hardening.py`, `tests/test_server_api.py`) | 1) 修复 `Compliance.vue` 切换状态/区域筛选后未自动调用 `loadFindings()` 的 Bug；<br>2) 修复 `Compliance.vue` 站点切换重复触发 `load()`（双倍请求）且未清空旧 `zoneFilter` 的 Bug；<br>3) 为 `Members.vue` 补齐 `ElMessage` 错误提示与 `router.replace().catch()` 兜底；<br>4) 修复 `tests/test_auth_hardening.py` 在离线/内网下调用真实 `msal.PublicClientApplication` 联网阻塞报错的问题（改用 `unittest.mock.patch`）；<br>5) 补充 `test_scan_registry_bounded_history` 单元测试并修正 `run_id` 断言字段。 |

---

## 需要你（公司电脑验证）

请在公司电脑（或本机）依次执行以下验证命令，并将终端输出粘贴到下方「用户回复区」：

### 1. 后端语法检查与全量单元测试

```powershell
# 如果在公司电脑（conda 环境为 ts-governance）：
conda activate ts-governance
git pull
python -m compileall -q server store scan remediate core tests
python -m unittest discover -s tests -v
```

*(如果在当前本机 `D:\TS-Project\s3scope` 且环境为 `s3scope`，可直接执行：)*

```powershell
cd D:\TS-Project\s3scope
& "D:\Anaconda\envs\s3scope\python.exe" -m compileall -q server store scan remediate core tests
& "D:\Anaconda\envs\s3scope\python.exe" -m unittest discover -s tests -v
```

### 2. 前端生产构建检查

```powershell
cd web
npm run build
cd ..
```

### 3. 服务启动冒烟验证

```powershell
python -m server
```

确认以下 3 项：
1. `unittest discover -s tests -v` **全部通过**（无 `FAIL` / `ERROR`，且无离线卡顿）。
2. `npm run build` **零报错**完成打包。
3. `python -m server` 正常启动监听，浏览器打开后合规审计页切换「状态/区域」下拉框可自动刷新列表，刷新页面后 URL 筛选条件保持不丢失。

---

## 用户回复区

（请在此粘贴命令输出或反馈结果）
======================================================================
FAIL: test_schema_version_and_tables (test_v20_compliance.SchemaV5Test.test_schema_version_and_tables)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "C:\Python_Projects\Pi\Pi-Trade-Secret\tests\test_v20_compliance.py", line 74, in test_schema_version_and_tables
    self.assertEqual(version, 7)
AssertionError: 8 != 7

----------------------------------------------------------------------
Ran 187 tests in 16.702s

FAILED (failures=1)

前端无问题
