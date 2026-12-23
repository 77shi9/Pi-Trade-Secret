# Round 59 — 全仓深度审计、Bug 修复与回归测试（v22.6）

## 本轮做了什么

对后端引擎、数据库视图、HTTP 客户端、API 服务层与巡检脚本做了逐行审计，修复 9 处具体 Bug/隐患并补充 8 项离线回归测试：

| 模块 | 修复 / 优化内容 |
| --- | --- |
| `server/app.py` | ① `/api/overview` 的 `groups_count` 与 `last_scan_time` 补齐按 `site` 过滤（多站点切站不再串显示全局汇总）；<br>② `/api/scan` 后台线程改为**先完成自动快照提交，再调用 `job.finish()`**，避免前端在快照落盘前提前停止轮询；<br>③ `init_schema()` 移至 `create_app()` 启动阶段执行一次，消除每次请求的重复开销及 4 处重复调用；<br>④ 合并 `/api/apply` 双数据库连接；`_site_url_from_conn()` 优先取 `scope_full` 记录；<br>⑤ `/api/audit` 修复 `target` 的 `LIKE` 通配符转义，并过滤 `action_types` 空值。 |
| `compliance/engine.py` | `effective_scopes()` 路径前缀匹配增加 `\`、`%`、`_` 转义（`ESCAPE '\'`），修复含下划线目录（如 `Proj_A`）误匹配 `Proj1A` 的问题。 |
| `compliance/zones.py` | ① `delete_zone()` 补删 `compliance_seen` 和 `compliance_check_runs`，消除删区后的孤儿趋势记录；<br>② `add_allow_entry()` 对已带 `user:` 前缀的大写邮箱统一转小写，避免白名单匹配失效。 |
| `store/schema.py` | ① 视图 `v_granted_folders` 补齐 `'/'` 路径边界，避免 `/Proj` 误匹配 `/Proj2`；<br>② 视图 `v_latest_runs` 与 `get_latest_full_runs()` 排除 `status = 'failed'` 扫描，避免失败扫描覆盖正常基线；<br>③ `init_schema()` 重建视图（`DROP VIEW IF EXISTS` + `CREATE VIEW`），确保旧库无缝生效；<br>④ `connect()` 增加 `timeout=10.0` 与 `PRAGMA busy_timeout = 10000`，降低后台扫描期间 SQLite 锁冲突。 |
| `core/http.py` | `pages()` 超过 `MAX_PAGES` 时记录错误并显式抛出 `RequestError`，不再静默截断。 |
| `server/state.py` | `ScanRegistry.start()` 的 `run_id` 增加 6 位随机后缀防同秒碰撞；补齐 `get()` / `current()` / `list_jobs()` 线程锁。 |
| `remediate/undo.py` | 清理 `build_undo_plan()` 中缩进错位的不可达死代码与重复初始化。 |
| `scripts/weekly_scan.ps1` | 修复 `prune exit code` 被后续 `zone check` 覆盖退出码的日志 Bug，修正步骤编号。 |
| `README.md` | 同步目录结构、当前状态与能力清单至 v22.5+ 现状。 |
| `tests/test_audit_fixes.py` | 新增 8 项回归测试，覆盖全部修复点。 |

## 质量数据

- **静态检查**：`pyflakes core server query compliance scan store remediate cli.py tests` **零告警**
- **离线测试**：`unittest discover -s tests` **166 / 166 全部通过**（+8 回归）

---

## 需要你（公司电脑验证）

```powershell
conda activate s3scope
git pull
python -m unittest discover -s tests
python cli.py status
python -m server
```

验证项（把结果或报错贴到下方回复区即可）：

1. **多站点仪表盘隔离**：切换不同站点，确认“站点组数量”和“最近扫描时间”随站点变化，不再显示全局汇总。
2. **扫描与自动快照时序**：在仪表盘启动一次扫描，等待完成后直接切到“快照”页，确认本次自动快照已立即出现。
3. **视图与白名单**：如存在带下划线的敏感区目录（或前缀相近的兄弟目录），核查一次确认无串目录误报；删除测试区域后确认“核查历史”无空白区域名残留。
4. **（可选）Round 58 遗留项**：如方便可顺带运行 `python probes\incremental_probe.py --site <目标站点>` 并贴回结果摘要。

---

## 用户回复区

（在这行下面写结果/粘贴命令输出；保存后执行：
`git add CHAT` → `git commit -m "round 59 回复"` → `git push`）
