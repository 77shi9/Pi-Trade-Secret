# Round 10 — 2026-11-27

## Round 09 判读 —— 重大结论 ✅✅

```
[OK] delete_role_assignment × 2 (HTTP 200)   ← Graph 自动清理成功！
verify: direct_grants 2 → 0
snapshot diff: 移除 2 行，精确检出
```

**你的判断正确，我此前的推断需要修正**：
- ❌ "需要管理员同意 Files.ReadWrite" —— 不需要！
- ✅ 你的 Site Owner 令牌（仅 Sites.Read.All）就能通过 Graph 删除直接授权
- 上次探测的 400 确实是假 id 的参数校验拦截，不是权限拦截

**意义**：文件/文件夹级直接授权的自动清理**已经打通**，
`plan → apply --apply → verify → diff` 全链路生产可用。
这是"一键剔除"的核心能力，无需任何额外授权。

## 剩余一个失败：链接收件人更新（400）

错误信息 "No Information provided to update the specified permission"
= **请求体格式问题**（不是权限）：Graph 要求 recipients 数组每项带
`"@odata.type": "microsoft.graph.sharingRecipient"`，且链接权限不接受
roles 字段。**v7.3 已修复**（测试同步更新）。

## Pi 做了什么（v7.3）

1. 修复链接 PATCH 请求体格式（@odata.type + 去掉 roles）
2. 43 个测试全过

## 需要你（公司电脑）—— 清掉最后一条链接

```powershell
git pull

# 1. 重新生成方案（只剩链接收件人更新一项）
python cli.py plan xuguifang@danfoss.com

# 2. dry-run 预览 → 真实执行
python cli.py apply plans\<最新json>.json https://danfoss.sharepoint.com/sites/TradeSecret
python cli.py apply plans\<最新json>.json https://danfoss.sharepoint.com/sites/TradeSecret --apply

# 3. 最终验证 —— 预期 residual=False（第一个完整零残留案例）
python cli.py verify xuguifang@danfoss.com https://danfoss.sharepoint.com/sites/TradeSecret
python cli.py snapshot diff --email xuguifang@danfoss.com

# 4. 推回
git add CHAT
git commit -m "round 10 回复"
git push
```

> 若 PATCH 仍 400：备用方案是用"整条撤销"（该链接还有另一位收件人 b，
> 撤销会影响他）——届时我改用"重建链接"策略（撤销后以你身份重建同类型
> 链接、只授给剩余收件人）。先试修复后的 PATCH。

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 10 回复"` → `git push`）

(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py apply plans\20261130T020055_b3a790.json https://danfoss.sharepoint.com/sites/TradeSecret
================================================================
预览（dry-run）  xuguifang@danfoss.com  (20261130T020055_b3a790) — 不会执行任何写操作
    1. [DRY-RUN] skip_system_group                  SharingLinks.ad5161b1-081a-403e-9819-b726cee977c9.Flexible.09ce0264-a0ca-4890-8497-838c3c021684 系统管理组，不可手动移除
    2. [DRY-RUN] skip_system_group                  Limited Access System Group For List 66d491e7-961a-4103-bf06-f9fa351f66cb 系统管理组，不可手动移除
    3. [DRY-RUN] skip_system_group                  Limited Access System Group For Web 59b88f73-04fc-4796-ba10-7da00955d81d 系统管理组，不可手动移除
    4. [DRY-RUN] update_sharing_link_recipients     /sites/TradeSecret/Trade Secret Library/Automatic File Categorization ['read']
2026-11-30 10:02:28,104 INFO    [APPLY] {"operation_id": "20261130T020055_b3a790", "target_email": "xuguifang@danfoss.com", "executed": 0, "ok": 0, "failed": 0, "skipped": 3, "apply_changes": false}
================================================================
执行 0 项: 成功 0 / 失败 0 / 跳过 3
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py apply plans\20261130T020055_b3a790.json https://danfoss.sharepoint.com/sites/TradeSecret --apply
================================================================
正式执行        xuguifang@danfoss.com  (20261130T020055_b3a790)
    1. [DRY-RUN] skip_system_group                  SharingLinks.ad5161b1-081a-403e-9819-b726cee977c9.Flexible.09ce0264-a0ca-4890-8497-838c3c021684 系统管理组，不可手动移除
    2. [DRY-RUN] skip_system_group                  Limited Access System Group For List 66d491e7-961a-4103-bf06-f9fa351f66cb 系统管理组，不可手动移除
    3. [DRY-RUN] skip_system_group                  Limited Access System Group For Web 59b88f73-04fc-4796-ba10-7da00955d81d 系统管理组，不可手动移除
2026-11-30 10:02:41,940 INFO    [AUTH] Loading token cache: C:\Python_Projects\Pi\Pi-Trade-Secret\.cache\msal_cache.bin
2026-11-30 10:02:42,386 INFO    [AUTH] Attempting silent authentication (scopes=['Sites.Read.All'])...
2026-11-30 10:02:42,389 INFO    [AUTH] Token acquired (audience=00000003-0000-0000-c000-000000000000, user=yong.hu@danfoss.com).
    4. [FAILED] update_sharing_link_recipients     /sites/TradeSecret/Trade Secret Library/Automatic File Categorization — HTTP 400 for /v1.0/drives/b!uYewc-mCeEq2cYTW8Jf-C3OPuFn8BJZHuhB9oAlV2B3nkdRmGpYDQb8G-fo1H2bL/items/01S4KOHXNRMFI22GQIHZAJQGNXE3HOS56J/permissions/09ce0264-a0ca-4890-8497-838c3c021684: {"error":{"code":"invalidRequest","message":"Invalid input: No Information provided to update the specifed permission","innerError":{"date":"2026-11-30T02:02:43","request-id":"61b9a3e0-f739-4d3f-b066-...（400=请求参数/格式问题，权限可能已通过——检查 id 有效性）
2026-11-30 10:02:43,186 INFO    [APPLY] {"operation_id": "20261130T020055_b3a790", "target_email": "xuguifang@danfoss.com", "executed": 1, "ok": 0, "failed": 1, "skipped": 3, "apply_changes": true}
================================================================
执行 1 项: 成功 0 / 失败 1 / 跳过 3
  [失败] update_sharing_link_recipients /sites/TradeSecret/Trade Secret Library/Automatic File Categorization: HTTP 400 for /v1.0/drives/b!uYewc-mCeEq2cYTW8Jf-C3OPuFn8BJZHuhB9oAlV2B3nkdRmGpYDQb8G-fo1H2bL/items/01S4KOHXNRMFI22GQIHZAJQGNXE3HOS56J/permissions/09ce0264-a0ca-4890-8497-838c3c021684: {"error":{"code":"invalidRequest","message":"Invalid input: No Information provided to update the specifed permission","innerError":{"date":"2026-11-30T02:02:43","request-id":"61b9a3e0-f739-4d3f-b066-...
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py verify xuguifang@danfoss.com https://danfoss.sharepoint.com/sites/TradeSecret
2026-11-30 10:04:30,015 INFO    [AUTH] Loading token cache: C:\Python_Projects\Pi\Pi-Trade-Secret\.cache\msal_cache.bin
2026-11-30 10:04:30,557 INFO    [AUTH] Attempting silent authentication (scopes=['Sites.Read.All'])...
2026-11-30 10:04:30,564 INFO    [AUTH] Token acquired (audience=00000003-0000-0000-c000-000000000000, user=yong.hu@danfoss.com).
2026-11-30 10:04:31,624 INFO    [AUTH] Attempting silent authentication (scopes=['https://danfoss.sharepoint.com/.default'])...
2026-11-30 10:04:31,626 INFO    [AUTH] Token acquired (audience=00000003-0000-0ff1-ce00-000000000000, user=yong.hu@danfoss.com).
2026-11-30 10:04:32,837 INFO    [SCAN] site=Trade Secret libraries=2
2026-11-30 10:04:35,107 INFO    [SCAN] library 'Documents' items=2 unique=False
2026-11-30 10:04:37,871 INFO    [SCAN] library 'Trade Secret Library' items=114 unique=True
2026-11-30 10:04:44,933 INFO    [SCAN] site groups=10
2026-11-30 10:04:46,309 INFO    [SCAN] delta map 'Documents': 3 entries
2026-11-30 10:04:47,165 INFO    [SCAN] delta map 'Trade Secret Library': 98 entries
2026-11-30 10:04:58,521 INFO    [SCAN] done run=20261130T020430_71db86 status=success objects=119 unique=9 requests=32
2026-11-30 10:04:58,549 INFO    [VERIFY] xuguifang@danfoss.com residual=False after={'direct_grants': 0, 'real_group_memberships': 0, 'link_recipient': 0, 'link_owner': 0}
================================================================
验证        xuguifang@danfoss.com
清除前      {'direct_grants': 0, 'real_group_memberships': 0, 'link_recipient': 1, 'link_owner': 0}
清除后      {'direct_grants': 0, 'real_group_memberships': 0, 'link_recipient': 0, 'link_owner': 0}
复扫        20261130T020430_71db86 (success, 32 请求)
结论        零残留（直接授权 / 组成员 / 链接收件人全部清零）
================================================================
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py snapshot diff --email xuguifang@danfoss.com
对比      #5 (2026-11-30T02:04:30+00:00) → #6 (2026-11-30T02:04:58+00:00)
筛选      xuguifang@danfoss.com
摘要      移除 1 / 新增 0 / 变化 1
  [移除] site_group      SharingLinks.ad5161b1-081a-403e-9819-b726cee977c9.Flexible.09ce0264-a0ca-4890-8497-838c3c021684  xuguifang@danfoss.com  
  [变化] sharing_link    /sites/TradeSecret/Trade Secret Library/Automatic File Categorization  link:09ce0264-a0ca-4890-8497-838c3c021684  view → view
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> 


这里的links是手动移除，现在你是不是确定links也和组权限一样，目前我没法自动去除，如果你不确定，那么可以让我设置一个links，然后你自动去除来测试
