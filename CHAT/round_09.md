# Round 09 — 2026-11-27

## 你的判断 + 我的修正

你说"单独文件权限和 links 清理不需要更高权限"——**有可能是对的**。

重新审视上次探测：Graph DELETE 用的是**假 permission id**（GUID 格式），
返回 **400 invalidRequest 而非 403**。Graph 的真实 permission id 是 base64
字符串，假 GUID 可能在参数校验层就被拒——**根本没走到权限判断层**。
也就是说"你的权限够不够"其实还没被真正测过。之前我说"需要管理员同意"
是基于 F0（用户级同意被禁）+ F2/F3（REST 403）的推断，但 Graph 路径
从未用真实 id 验证过。

**结论：不用再探测——直接用真实目标测试。** 那 3 处直接授权 + 1 条链接
本来就是要清的，`apply --apply` 既是测试也是清理：
- 成功 → 权限够，自动清理链路打通，以后全部一键
- 403 → 确认真的需要管理员，降级手动（链接已按人员过滤）
- 检测变化的能力已实证（你两轮手动清理都被 verify/diff 检出）

## Pi 做了什么（v7.2）

apply 的失败输出增加判读提示（403=需管理员 / 400=参数问题权限可能已过）。

## 需要你（公司电脑）——真实写权限测试 + 一键清理

```powershell
git pull

# 1. 重新生成方案（拿到最新的操作清单）
python cli.py plan xuguifang@danfoss.com

# 2. dry-run 预览（不写入，确认操作列表）
#    注意 apply 的参数是 <plan.json> <site-url>，不是邮箱
python cli.py apply plans\<最新生成的文件名>.json https://danfoss.sharepoint.com/sites/TradeSecret

# 3. 真实执行（ Graph DELETE 用真实 permission id——这就是写权限的最终判定）
python cli.py apply plans\<最新生成的文件名>.json https://danfoss.sharepoint.com/sites/TradeSecret --apply

# 4. 验证变化
python cli.py verify xuguifang@danfoss.com https://danfoss.sharepoint.com/sites/TradeSecret
python cli.py snapshot diff --email xuguifang@danfoss.com

# 5. 推回全部输出
git add CHAT
git commit -m "round 09 回复"
git push
```

**判读表**：

| apply 结果 | 含义 | 下一步 |
| --- | --- | --- |
| 全部 [OK] | 你的权限够，自动清理打通 | verify 应显示 residual=False；以后同类清理全一键 |
| [FAILED] 403 | 确认需管理员 | 走手动深链接（已按人员过滤）+ 申请一次管理员同意 |
| 部分成功 | Graph 可用、REST 组移除不可用（预期内） | 组移除继续手动 |

> 注意：步骤 3 是**真实写操作**（移除 xuguifang 的 3 处直接授权 +
> 从链接收件人里移除他）。这正是我们本来要做的治理动作，不是破坏性测试。

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 09 回复"` → `git push`）

(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py plan xuguifang@danfoss.com
================================================================
清除方案    xuguifang@danfoss.com  (20261130T015218_38ceff)
数据源      扫描 20261130T013649_644e31
操作        6 项，其中可自动执行 3 项（需写权限），带手动链接 3 项
    1. delete_role_assignment             [graph ] /sites/TradeSecret/Trade Secret Library/02_NPD write
        手动入口: https://danfoss.sharepoint.com/sites/TradeSecret/_layouts/15/user.aspx?obj=%7B66d491e7-961a-4103-bf06-f9fa351f66cb%7D,288,LISTITEM&List=%7B66d491e7-961a-4103-bf06-f9fa351f66cb%7D
    2. delete_role_assignment             [graph ] /sites/TradeSecret/Trade Secret Library/Automatic File Categorization write
        手动入口: https://danfoss.sharepoint.com/sites/TradeSecret/_layouts/15/user.aspx?obj=%7B66d491e7-961a-4103-bf06-f9fa351f66cb%7D,15,LISTITEM&List=%7B66d491e7-961a-4103-bf06-f9fa351f66cb%7D
    3. skip_system_group                  [-     ] SharingLinks.ad5161b1-081a-403e-9819-b726cee977c9.Flexible.09ce0264-a0ca-4890-8497-838c3c021684 系统管理组，不可手动移除
    4. skip_system_group                  [-     ] Limited Access System Group For List 66d491e7-961a-4103-bf06-f9fa351f66cb 系统管理组，不可手动移除
    5. skip_system_group                  [-     ] Limited Access System Group For Web 59b88f73-04fc-4796-ba10-7da00955d81d 系统管理组，不可手动移除
    6. update_sharing_link_recipients     [graph ] /sites/TradeSecret/Trade Secret Library/Automatic File Categorization ['read']
        手动入口: https://danfoss.sharepoint.com/sites/TradeSecret/_layouts/15/user.aspx
================================================================
提示: 无写权限时，按『手动入口』链接在浏览器执行；完成后运行 verify 验证零残留

################################################################
[行动指南] 目标: xuguifang@danfoss.com
################################################################
按顺序打开下面的链接，每页内找到该成员的授权并移除:

  [1] /sites/TradeSecret/Trade Secret Library/02_NPD
      操作: 移除其 write
      → https://danfoss.sharepoint.com/sites/TradeSecret/_layouts/15/user.aspx?obj=%7B66d491e7-961a-4103-bf06-f9fa351f66cb%7D,288,LISTITEM&List=%7B66d491e7-961a-4103-bf06-f9fa351f66cb%7D&userFilter=xuguifang%40danfoss.com&p=true   (已按人员过滤)

  [2] /sites/TradeSecret/Trade Secret Library/Automatic File Categorization
      操作: 移除其 write
      → https://danfoss.sharepoint.com/sites/TradeSecret/_layouts/15/user.aspx?obj=%7B66d491e7-961a-4103-bf06-f9fa351f66cb%7D,15,LISTITEM&List=%7B66d491e7-961a-4103-bf06-f9fa351f66cb%7D&userFilter=xuguifang%40danfoss.com&p=true   (已按人员过滤)

  [3] /sites/TradeSecret/Trade Secret Library/Automatic File Categorization
      操作: 移除其 ['read']
      → https://danfoss.sharepoint.com/sites/TradeSecret/_layouts/15/user.aspx   (页面内搜索邮箱)

全部完成后执行:
  python cli.py verify xuguifang@danfoss.com https://danfoss.sharepoint.com/sites/TradeSecret
  python cli.py snapshot diff --email xuguifang@danfoss.com
################################################################
方案已写入 plans\20261130T015218_38ceff.json
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py apply plans 20261130T015218_38ceff.json https://danfoss.sharepoint.com/sites/TradeSecret
usage: s3scope [-h] {scan,status,dump,query,plan,apply,verify,snapshot} ...
s3scope: error: unrecognized arguments: https://danfoss.sharepoint.com/sites/TradeSecret
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py apply plans\20261130T015218_38ceff.json https://danfoss.sharepoint.com/sites/TradeSecret
================================================================
预览（dry-run）  xuguifang@danfoss.com  (20261130T015218_38ceff) — 不会执行任何写操作
    1. [DRY-RUN] delete_role_assignment             /sites/TradeSecret/Trade Secret Library/02_NPD write
    2. [DRY-RUN] delete_role_assignment             /sites/TradeSecret/Trade Secret Library/Automatic File Categorization write
    3. [DRY-RUN] skip_system_group                  SharingLinks.ad5161b1-081a-403e-9819-b726cee977c9.Flexible.09ce0264-a0ca-4890-8497-838c3c021684 系统管理组，不可手动移除
    4. [DRY-RUN] skip_system_group                  Limited Access System Group For List 66d491e7-961a-4103-bf06-f9fa351f66cb 系统管理组，不可手动移除
    5. [DRY-RUN] skip_system_group                  Limited Access System Group For Web 59b88f73-04fc-4796-ba10-7da00955d81d 系统管理组，不可手动移除
    6. [DRY-RUN] update_sharing_link_recipients     /sites/TradeSecret/Trade Secret Library/Automatic File Categorization ['read']
2026-11-30 09:55:22,388 INFO    [APPLY] {"operation_id": "20261130T015218_38ceff", "target_email": "xuguifang@danfoss.com", "executed": 0, "ok": 0, "failed": 0, "skipped": 3, "apply_changes": false}
================================================================
执行 0 项: 成功 0 / 失败 0 / 跳过 3
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py apply plans\20261130T015218_38ceff.json https://danfoss.sharepoint.com/sites/TradeSecret --apply
================================================================
正式执行        xuguifang@danfoss.com  (20261130T015218_38ceff)
2026-11-30 09:55:50,280 INFO    [AUTH] Loading token cache: C:\Python_Projects\Pi\Pi-Trade-Secret\.cache\msal_cache.bin
2026-11-30 09:55:50,735 INFO    [AUTH] Attempting silent authentication (scopes=['Sites.Read.All'])...
2026-11-30 09:55:50,735 INFO    [AUTH] Token acquired (audience=00000003-0000-0000-c000-000000000000, user=yong.hu@danfoss.com).
    1. [OK    ] delete_role_assignment             /sites/TradeSecret/Trade Secret Library/02_NPD (HTTP 200)
    2. [OK    ] delete_role_assignment             /sites/TradeSecret/Trade Secret Library/Automatic File Categorization (HTTP 200)
    3. [DRY-RUN] skip_system_group                  SharingLinks.ad5161b1-081a-403e-9819-b726cee977c9.Flexible.09ce0264-a0ca-4890-8497-838c3c021684 系统管理组，不可手动移除
    4. [DRY-RUN] skip_system_group                  Limited Access System Group For List 66d491e7-961a-4103-bf06-f9fa351f66cb 系统管理组，不可手动移除
    5. [DRY-RUN] skip_system_group                  Limited Access System Group For Web 59b88f73-04fc-4796-ba10-7da00955d81d 系统管理组，不可手动移除
    6. [FAILED] update_sharing_link_recipients     /sites/TradeSecret/Trade Secret Library/Automatic File Categorization — HTTP 400 for /v1.0/drives/b!uYewc-mCeEq2cYTW8Jf-C3OPuFn8BJZHuhB9oAlV2B3nkdRmGpYDQb8G-fo1H2bL/items/01S4KOHXNRMFI22GQIHZAJQGNXE3HOS56J/permissions/09ce0264-a0ca-4890-8497-838c3c021684: {"error":{"code":"invalidRequest","message":"Invalid input: No Information provided to update the specifed permission","innerError":{"date":"2026-11-30T01:55:53","request-id":"74147a06-a91e-42d6-b2e3-...（400=请求参数/格式问题，权限可能已通过——检查 id 有效性）
2026-11-30 09:55:53,195 INFO    [APPLY] {"operation_id": "20261130T015218_38ceff", "target_email": "xuguifang@danfoss.com", "executed": 3, "ok": 2, "failed": 1, "skipped": 3, "apply_changes": true}
================================================================
执行 3 项: 成功 2 / 失败 1 / 跳过 3
  [失败] update_sharing_link_recipients /sites/TradeSecret/Trade Secret Library/Automatic File Categorization: HTTP 400 for /v1.0/drives/b!uYewc-mCeEq2cYTW8Jf-C3OPuFn8BJZHuhB9oAlV2B3nkdRmGpYDQb8G-fo1H2bL/items/01S4KOHXNRMFI22GQIHZAJQGNXE3HOS56J/permissions/09ce0264-a0ca-4890-8497-838c3c021684: {"error":{"code":"invalidRequest","message":"Invalid input: No Information provided to update the specifed permission","innerError":{"date":"2026-11-30T01:55:53","request-id":"74147a06-a91e-42d6-b2e3-...
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py verify xuguifang@danfoss.com https://danfoss.sharepoint.com/sites/TradeSecret
2026-11-30 09:56:05,058 INFO    [AUTH] Loading token cache: C:\Python_Projects\Pi\Pi-Trade-Secret\.cache\msal_cache.bin
2026-11-30 09:56:05,448 INFO    [AUTH] Attempting silent authentication (scopes=['Sites.Read.All'])...
2026-11-30 09:56:05,451 INFO    [AUTH] Token acquired (audience=00000003-0000-0000-c000-000000000000, user=yong.hu@danfoss.com).
2026-11-30 09:56:05,958 INFO    [AUTH] Attempting silent authentication (scopes=['https://danfoss.sharepoint.com/.default'])...
2026-11-30 09:56:05,965 INFO    [AUTH] Token acquired (audience=00000003-0000-0ff1-ce00-000000000000, user=yong.hu@danfoss.com).
2026-11-30 09:56:07,165 INFO    [SCAN] site=Trade Secret libraries=2
2026-11-30 09:56:09,016 INFO    [SCAN] library 'Documents' items=2 unique=False
2026-11-30 09:56:11,703 INFO    [SCAN] library 'Trade Secret Library' items=114 unique=True
2026-11-30 09:56:18,801 INFO    [SCAN] site groups=10
2026-11-30 09:56:19,795 INFO    [SCAN] delta map 'Documents': 3 entries
2026-11-30 09:56:20,600 INFO    [SCAN] delta map 'Trade Secret Library': 98 entries
2026-11-30 09:56:30,025 INFO    [SCAN] done run=20261130T015605_1e82a4 status=success objects=119 unique=9 requests=32
2026-11-30 09:56:30,047 INFO    [VERIFY] xuguifang@danfoss.com residual=True after={'direct_grants': 0, 'real_group_memberships': 0, 'link_recipient': 1, 'link_owner': 0}
================================================================
验证        xuguifang@danfoss.com
清除前      {'direct_grants': 2, 'real_group_memberships': 0, 'link_recipient': 1, 'link_owner': 0}
清除后      {'direct_grants': 0, 'real_group_memberships': 0, 'link_recipient': 1, 'link_owner': 0}
复扫        20261130T015605_1e82a4 (success, 32 请求)
结论        仍有残留：
  [链接]     /sites/TradeSecret/Trade Secret Library/Automatic File Categorization view/users
================================================================
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py snapshot diff --email xuguifang@danfoss.com
对比      #3 (2026-11-30T01:56:05+00:00) → #4 (2026-11-30T01:56:30+00:00)
筛选      xuguifang@danfoss.com
摘要      移除 2 / 新增 0 / 变化 0
  [移除] role_assignment /sites/TradeSecret/Trade Secret Library/02_NPD  xuguifang@danfoss.com  write
  [移除] role_assignment /sites/TradeSecret/Trade Secret Library/Automatic File Categorization  xuguifang@danfoss.com  write
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> 

