# Round 60 — 特殊字符路径（& / () / _ / '）URL 编码与 SQL 转义审计修复（v22.7）

## 本轮做了什么

针对真实生产站点中含 `&`、`()`、`_` 的高权重目录（如 `06_Waffle&Cell Design/01_Waffle`、`02_NPD/62/C62(L)-EZ`），完成了 `scan/`、`compliance/`、`remediate/`、`query/`、`server/`、`web/` 全仓路径编码审计，并修复 4 处具体隐患：

| 模块 | 审计结论与修复内容 |
| --- | --- |
| `scan/expansion.py` | `_path_lookup()` 已用 `quote(rel, safe='/')` 正确编码 `&`（`%26`）、`(`（`%28`）、`)`（`%29`）和空格；**修复**：补齐 Graph 路径寻址标准闭合冒号（`root:/{encoded}:?$select=id`），并给 `root_path` 前缀切片增加 `'/'` 边界检查。 |
| `compliance/engine.py` | **发现并修复遗漏 Bug**：`collect_zone_state()` 统计 `objects_in_zone` 时仍使用未转义的 `path LIKE ? || '/%'`，已改为转义 `\`、`%`、`_` 并加 `ESCAPE '\'`，避免带下划线的目录对象数串算。 |
| `remediate/apply.py` | **发现并修复隐患**：`remove_site_group_member` 构造 OData 字符串字面量 `@v='{encoded}'` 时未将单引号 `'` 转义为 `''`（欧洲姓名如 `o'connor@...` 会触发 OData 语法报错），现已在 `quote()` 前先做 `replace("'", "''")`。 |
| `query/files.py` | **优化**：`search_files()` 与 `list_folders()` 补齐 `\`、`%`、`_` 的 `LIKE ... ESCAPE '\'` 转义，搜索 `06_Waffle&Cell` 等带下划线目录名时精确字面匹配。 |
| `core/parse.py` & `web/src/` | 已核查确认安全：`server_relative_path()` 正确 `unquote()` 解码 Graph `webUrl`；前端全部 `api()` 调用均使用 `URLSearchParams` 或 `encodeURIComponent()`，无未编码拼接风险。 |
| `tests/test_audit_fixes.py` | 新增 4 项回归测试，覆盖 `06_Waffle&Cell Design`、`C62(L)-EZ` 的 Graph 编码、`objects_in_zone` 下划线隔离、OData 单引号转义及文件/目录搜索转义。 |

## 质量数据

- **静态检查**：`pyflakes core server query compliance scan store remediate cli.py tests` **零告警**
- **离线测试**：`unittest discover -s tests` **170 / 170 全部通过**（+4 回归）

---

## 需要你（公司电脑验证）

```powershell
conda activate ts-governance
git pull
python -m unittest discover -s tests
```

1. 确认 **170 项测试全部通过**。
2. （可选）启动 `python -m server`，在白名单页对 `06_Waffle&Cell Design/01_Waffle` 或 `C62(L)-EZ` 做一次基线/实时核查，并在文件搜索页搜 `06_Waffle&Cell`，确认正常返回无报错。

---

## 用户回复区

（在这行下面写结果/粘贴命令输出；保存后执行：
`git add CHAT` → `git commit -m "round 60 回复"` → `git push`）
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python -m unittest discover -s tests
C:\Users\U456494\AppData\Local\anaconda3\envs\ts-governance\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
  from starlette.testclient import TestClient as TestClient  # noqa
......[HTTP] Pagination exceeded MAX_PAGES=2 at /v1.0/$batch
................................    1. [OK    ] delete_role_assignment             /sites/TS/Docs/sub (HTTP 200)
.    1. [OK    ] remove_site_group_member           TS Owners (HTTP 200)
.[APPLY] PATCH recipients rejected (400); falling back to revoke + re-invite
    1. [OK    ] update_sharing_link_recipients     /sites/TS/Docs/sub (HTTP 200)
.    1. [DRY-RUN] delete_role_assignment             /sites/TS/Docs/sub write
.................    1. [DRY-RUN] delete_role_assignment             /sites/TS/Docs/sub write
    1. [OK    ] delete_role_assignment             /sites/TS/Docs/sub (HTTP 200)
...............    1. [OK    ] delete_role_assignment             /sites/TS/Docs/sub (HTTP 200)
.......................................................    1. [DRY-RUN] delete_role_assignment             /sites/TS/Docs/sub write
    1. [OK    ] delete_role_assignment             /sites/TS/Docs/sub (HTTP 200)
..........................    1. [OK    ] delete_role_assignment             /sites/TS/Docs/sub (HTTP 200)
..    1. [OK    ] delete_role_assignment             /sites/TS/Docs/sub (HTTP 200)
    1. [DRY-RUN] grant_permission                   /sites/TS/Docs/sub ['write']
    1. [OK    ] grant_permission                   /sites/TS/Docs/sub (HTTP 200)
..    1. [OK    ] delete_role_assignment             /sites/TS/Docs/sub (HTTP 200)
...    1. [OK    ] delete_role_assignment             /sites/TS/Docs/sub (HTTP 200)
......[SCAN] partial scan: stale rows kept (prune requires a complete enumeration)
...
----------------------------------------------------------------------
Ran 170 tests in 13.828s
