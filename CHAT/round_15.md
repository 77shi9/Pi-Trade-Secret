# Round 15 — 2026-11-30

## Round 14 大规模扫描判读（BPHE RDE Engineering：202,742 对象）

实测：继承率 99.95%，权限读取仅 100 次（作用域模型兑现）；
但耗时 74.5 分钟（1359 请求），状态 partial（50 错误）。

## 性能解剖：id 解析占绝对大头

| 阶段 | 请求数 | 说明 |
| --- | --- | --- |
| 文件枚举 | ~203 | 每页 1000 条，高效 |
| **id 映射（delta）** | **~1014** | 为 101 个作用域翻遍 20 万对象——不划算 |
| 组 + 成员 | ~112 | 逐组查询（端点无联查，结构限制） |
| 权限读取 | ~100 | 仅独立作用域 |
| 平均延迟 | 3.3 秒/请求 | 异常（对照站点 0.9 秒）——疑似限流退避注水 |

## v9.0 修正方案：惰性 id 解析（Pi 分析，详见对话）

- 废弃全量 delta，只为独立作用域按路径寻址（101 请求替代 1014 页）
- 混合阈值：独立作用域 > 300 时自动切回全量 delta
- 风险已评估：路径特殊字符（错误报告兜底）、作用域多时反转（阈值兜底）
- 附带修复：继承率 99.95% 显示为 100.0% 的舍入问题

## 需要你（公司电脑）——诊断数据采集

```powershell
git pull

# 1. 最近一次扫描的分阶段耗时 + 错误详情（关键：确认 50 个错误的性质）
python -c "import sqlite3,json; c=sqlite3.connect('data/governance.sqlite3'); c.row_factory=sqlite3.Row; r=c.execute('SELECT stats_json, errors_json FROM scan_runs ORDER BY started_at DESC, rowid DESC LIMIT 1').fetchone(); s=json.loads(r['stats_json']); print(json.dumps({'stage_seconds': s.get('stage_seconds'), 'errors': json.loads(r['errors_json'])[:10]}, ensure_ascii=False, indent=2))"

# 2. 站点当前状态概览（是否有漏读权限的作用域）
python cli.py status

# 3. 推回
git add CHAT
git commit -m "round 15 回复"
git push
```

判读目标：
- stage_seconds 验证"id 解析占大头"的推断
- errors 类型分布决定修复方向（429 限流 / 超时 / 404）

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 15 回复"` → `git push`）


(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> git pull               
Already up to date.
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python -c "import sqlite3,json; c=sqlite3.connect('data/governance.sqlite3'); c.row_factory=sqlite3.Row; r=c.execute('SELECT stats_json, errors_json FROM scan_runs ORDER BY started_at DESC, rowid DESC LIMIT 1').fetchone(); s=json.loads(r['stats_json']); print(json.dumps({'stage_seconds': s.get('stage_seconds'), 'errors': json.loads(r['errors_json'])[:10]}, ensure_ascii=False, indent=2))"
{
  "stage_seconds": null,
  "errors": [
    {
      "stage": "group_members",
      "target": "Limited Access System Group",
      "error": "HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(117)/users: {\"odata.error\":{\"code\":\"-2147024891, System.UnauthorizedAccessException\",\"message\":{\"lang\":\"en-US\",\"value\":\"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))\"}}}"
    },
    {
      "stage": "group_members",
      "target": "SharingLinks.0552bff2-6579-43f1-b9df-68fd7b13febb.Flexible.6a519628-8aaa-4d46-8b12-50cb27d60aec",
      "error": "HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(230)/users: {\"odata.error\":{\"code\":\"-2147024891, System.UnauthorizedAccessException\",\"message\":{\"lang\":\"en-US\",\"value\":\"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))\"}}}"
    },
    {
      "stage": "group_members",
      "target": "SharingLinks.057b8e26-fe0e-4b57-8785-cbf4646f1183.Flexible.8b2c4660-dc56-48f4-b558-c0d0a67de998",
      "error": "HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(208)/users: {\"odata.error\":{\"code\":\"-2147024891, System.UnauthorizedAccessException\",\"message\":{\"lang\":\"en-US\",\"value\":\"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))\"}}}"
    },
    {
      "stage": "group_members",
      "target": "SharingLinks.112fecd0-3ce4-4d7d-8ff5-85055eb79e0c.Flexible.1139a3ea-63e7-4b08-b0b9-edf851d80e62",
      "error": "HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(201)/users: {\"odata.error\":{\"code\":\"-2147024891, System.UnauthorizedAccessException\",\"message\":{\"lang\":\"en-US\",\"value\":\"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))\"}}}"
    },
    {
      "stage": "group_members",
      "target": "SharingLinks.113dfd21-09fc-4d27-ae69-9767458dd8f5.Flexible.325523bb-75f6-4407-9603-6cb604e6490b",
      "error": "HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(99)/users: {\"odata.error\":{\"code\":\"-2147024891, System.UnauthorizedAccessException\",\"message\":{\"lang\":\"en-US\",\"value\":\"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))\"}}}"
    },
    {
      "stage": "group_members",
      "target": "SharingLinks.195fcf19-73e9-466f-bcca-81bf41698b97.Flexible.ef6b72f9-d5b0-4368-a1b7-c10807103ce4",
      "error": "HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(105)/users: {\"odata.error\":{\"code\":\"-2147024891, System.UnauthorizedAccessException\",\"message\":{\"lang\":\"en-US\",\"value\":\"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))\"}}}"
    },
    {
      "stage": "group_members",
      "target": "SharingLinks.1bee81ff-dc21-4d2c-997d-6543fe97d732.Flexible.c324234b-0850-463e-88e4-85a8eafb7e15",
      "error": "HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(118)/users: {\"odata.error\":{\"code\":\"-2147024891, System.UnauthorizedAccessException\",\"message\":{\"lang\":\"en-US\",\"value\":\"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))\"}}}"
    },
    {
      "stage": "group_members",
      "target": "SharingLinks.1c6b2e94-6e8a-4d1b-a26a-fce072d2f3d4.Flexible.974e7a6c-3b4f-4198-9e47-ac0f6ac402c4",
      "error": "HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(104)/users: {\"odata.error\":{\"code\":\"-2147024891, System.UnauthorizedAccessException\",\"message\":{\"lang\":\"en-US\",\"value\":\"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))\"}}}"
    },
    {
      "stage": "group_members",
      "target": "SharingLinks.1dd4d81d-c146-4e09-b333-ed6f812141b9.Flexible.2c69775d-0c8c-4c14-a448-a06049ace2a3",
      "error": "HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(229)/users: {\"odata.error\":{\"code\":\"-2147024891, System.UnauthorizedAccessException\",\"message\":{\"lang\":\"en-US\",\"value\":\"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))\"}}}"
    },
    {
      "stage": "group_members",
      "target": "SharingLinks.209650e8-7b7f-47c5-b260-84a26219dd0c.Flexible.fe423a5b-e733-4ddd-adef-2a844bea44d4",
      "error": "HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(42)/users: {\"odata.error\":{\"code\":\"-2147024891, System.UnauthorizedAccessException\",\"message\":{\"lang\":\"en-US\",\"value\":\"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))\"}}}"
    }
  ]
}
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py status
数据库      C:\Python_Projects\Pi\Pi-Trade-Secret\data\governance.sqlite3  (schema v2)
最近运行    20261130T081606_650f22  partial  2026-11-30T08:16:06+00:00 -> 2026-11-30T09:30:35+00:00
对象/作用域 202742 / 101  (继承率 100.0%)
API 请求    1359 次 (权限读取 100 次)
  [错误] group_members: Limited Access System Group — HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(117)/users: {"odata.error":{"code":"-2147024891, System.UnauthorizedAccessException","message":{"lang":"en-US","value":"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))"}}}
  [错误] group_members: SharingLinks.0552bff2-6579-43f1-b9df-68fd7b13febb.Flexible.6a519628-8aaa-4d46-8b12-50cb27d60aec — HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(230)/users: {"odata.error":{"code":"-2147024891, System.UnauthorizedAccessException","message":{"lang":"en-US","value":"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))"}}}
  [错误] group_members: SharingLinks.057b8e26-fe0e-4b57-8785-cbf4646f1183.Flexible.8b2c4660-dc56-48f4-b558-c0d0a67de998 — HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(208)/users: {"odata.error":{"code":"-2147024891, System.UnauthorizedAccessException","message":{"lang":"en-US","value":"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))"}}}
  [错误] group_members: SharingLinks.112fecd0-3ce4-4d7d-8ff5-85055eb79e0c.Flexible.1139a3ea-63e7-4b08-b0b9-edf851d80e62 — HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(201)/users: {"odata.error":{"code":"-2147024891, System.UnauthorizedAccessException","message":{"lang":"en-US","value":"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))"}}}
  [错误] group_members: SharingLinks.113dfd21-09fc-4d27-ae69-9767458dd8f5.Flexible.325523bb-75f6-4407-9603-6cb604e6490b — HTTP 403 for /sites/BPHERDEEngineering/_api/web/sitegroups(99)/users: {"odata.error":{"code":"-2147024891, System.UnauthorizedAccessException","message":{"lang":"en-US","value":"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))"}}}
存储        作用域 113 / 对象 202860 / 角色授权 1291 / 共享链接 43 / 主体 84 / 站点组 67
最大作用域 (inheriting_count):
  folder  122399  /sites/BPHERDEEngineering/Shared Documents/General
  folder   43496  /sites/BPHERDEEngineering/Shared Documents/General/04_Sample/02_HY_Sample workshop history data
  folder   22721  /sites/BPHERDEEngineering/Shared Documents/General/01_Technology
  folder    3604  /sites/BPHERDEEngineering/Shared Documents/General/02_NPD/XB67
  folder    3074  /sites/BPHERDEEngineering/Shared Documents/General/01_Technology/TD2503 B3-030AS
  folder    2006  /sites/BPHERDEEngineering/Shared Documents/General/02_NPD/B3-260C
  folder    1874  /sites/BPHERDEEngineering/Shared Documents/General/01_Technology/Material StS
  folder    1530  /sites/BPHERDEEngineering/Shared Documents/General/06_Waffle&Cell Design/01_Waffle
  folder     843  /sites/BPHERDEEngineering/Shared Documents/General/02_NPD/62/C62(L)-EZ
  folder     342  /sites/BPHERDEEngineering/Shared Documents/General/19_Marketing facilitates/Product rendered images
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> 


2026-12-05 16:50:10,288 INFO    [SCAN] done run=20261205T083153_4d8672 status=success objects=202881 unique=101 requests=411

============================================================
站点        BPHE RDE Engineering
对象        202881 个 (站点 1 / 库 1 / 文件夹 21292 / 文件 181587)
独立作用域  101 个 (站点 1 / 库 1 / 文件夹 39 / 文件 60)  ← 例外权限
继承率      99.95%  (202780 个对象未读取权限)
权限读取    100 次（仅独立作用域）
API 请求    411 次
阶段耗时    枚举 0s / 权限 0s / id映射 0s / 组 0s / 其他 0s
授权        角色授权 1198 行 / 共享链接 41 条 / 站点组 56 组 4 成员
数据库      C:\Python_Projects\Pi\Pi-Trade-Secret\data\governance.sqlite3
运行        20261205T083153_4d8672  状态 success  耗时 1091.6s  错误 0
============================================================