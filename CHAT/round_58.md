# Round 58 — 二期第一批完成（v22.0–v22.5）：两个真 Bug + 你点名的六项

## 已复现、已修复、已回归的两个 Bug

| Bug | 复现方式 | 修复 | 回归测试 |
| --- | --- | --- | --- |
| **多站点互相覆盖** | 双站点模拟扫描：后扫站点抢走先扫站点的 `web` 根节点与组名，站点 1 白名单区域报"路径不存在" | 键全面站点化：`web:{siteId}`、`spgroup:{siteId}:{id}`；**schema v6 迁移（迁移前自动备份 DB + 失败回滚）**；/api/groups 按（站点，组）归并成员 | 7 个（含迁移重放、备份存在性、双站点隔离） |
| **实时核查清空仪表盘** | 核查前仪表盘正常 → 核查后对象数/继承率/耗时全空 | overview 限定 `scan_mode='scope_full'` | 1 个（核查前后 last_run 不变） |

**公司电脑必做**：重启后首次 `python cli.py status` 会触发 v6 迁移（自动备份 `data/governance.sqlite3.backup-v5-*`），**每个站点重扫一次**即可恢复全部底账。

## 你点名的六项

| # | 交付 |
| --- | --- |
| 4 页站点过滤 | overview/history/timeline/audit 全部支持 site 参数；前端四页已接入；时间线不再两站混图 |
| T6 每周自动核查 | weekly_scan.ps1 追加 `cli.py zone check`——不再依赖手动点按钮 |
| T7 违规历史 | compliance_seen（首次/最近发现、次数）+ compliance_check_runs 趋势 + /api/compliance/trend + 白名单页"核查历史"表（新增/已消除列） |
| T8 清理撤销 | 审计补 detail_json/site_id；反向操作 grant_permission（重新授权）/re_add_group_member（加回组）；日志页"撤销此清理"按钮；cli undo --list/--apply；dry-run 默认 + 审计 |
| T12 | GitHub Actions CI（pyflakes+unittest / 前端 build）、scripts/setup.ps1 一键环境、docs/USER_GUIDE.md 用户手册 |
| T17 增量探针 | probes/incremental_probe.py（getchanges 权限/令牌/信噪比三问，只读）——**在公司电脑跑**，JSON 回传后判断是否立项实现（预计 3–5 天，结果不确定） |

## 质量数据

**158 个测试全过**（+10 回归）；pyflakes 全清；构建通过；冒烟 PASS。版本：v22.0 → v22.5（每步一 tag）。

## 待办提醒（未消失）

- v22.1 tag 指向的提交含一个已修复的 overview 缺陷——**回滚请用 v22.2 之后**或直接用 main
- 组成员 17→2 诊断（等你跑那条 SQL）；白名单精确性验收；round_52 A/B/C

## 公司电脑验证

```powershell
conda activate s3scope
git pull
cd web; npm install; npm run build; cd ..
python cli.py status          # 触发 v6/v7 迁移，确认 schema v7 + 备份文件出现
python -m server              # Ctrl+F5
```

1. 双站点先后扫描 → 例外权限树/成员/组切换站点 → 站点 1 的站点级授权不再丢失
2. 白名单实时核查一次 → 仪表盘数据**不变空**
3. 仪表盘/历史/时间线/操作日志切站点 → 数据按站点隔离
4. 治理操作日志 → 展开一次真实清理 → "撤销此清理" → 预览 → 确认
5. 白名单页"核查历史"表出现（跑两次核查后）
6. （可选）`python probes\incremental_probe.py --site <HMS 站点>` → JSON 回传

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 58 回复"` → `git push`）
