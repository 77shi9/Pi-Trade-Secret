# Round 11 — 2026-11-27

## Round 10 判读 —— 第一个完整零残留案例 🎉

```
verify: residual=False（直接授权 / 组成员 / 链接收件人 全部清零）
diff:   精确检出 SharingLinks 系统组自动消失 + 链接收件人变化
```

xuguifang 的完整清权闭环：**发现（query）→ 自动清除（apply，2 处授权）
→ 手动清除（链接 + 组）→ 验证（verify 零残留）→ 留痕（snapshot diff）**。
论文核心章节的直接素材，全部有真实数据。

## 关于你的问题："links 是否确认和组一样无法自动去除？"

**未确认，还有两条路没试**。PATCH 收件人两次 400（roles 加/不加都试过），
说明这个端点对此类链接有限制，但：
1. **DELETE 整条链接**——删除能力已被证明可用（role assignment 同族端点），推测对链接有效
2. **DELETE + 重新 invite**——撤销后以你的身份重建，只授给剩余收件人
   （代价：链接 URL 会变；已实现为回退策略）

v7.4 已实现**自动回退链**：先试 PATCH → 400 则自动转 DELETE+invite。
失败不再中止，审计里记录每步。

## 需要你（公司电脑）—— 用测试链接实测（接受你的提议）

```powershell
git pull
```

**第一步（网页操作）**：在 Test_Permission.docx（或任意测试文件）上创建两个测试链接：
- **测试链接 A**：指定人员链接，只给一个测试账号（如再授 xuguifang 或别的测试邮箱）→ 用于测**单收件人整条撤销**
- **测试链接 B**：指定人员链接，给两个收件人（如 xuguifang + yong.hu）→ 用于测**多人链接只移除一人**

**第二步（自动清理）**：
```powershell
# 重扫拿到新链接
python cli.py scan https://danfoss.sharepoint.com/sites/TradeSecret

# 生成方案（会包含两条测试链接的操作）
python cli.py plan <测试邮箱>

# 预览 → 执行
python cli.py apply plans\<最新json>.json https://danfoss.sharepoint.com/sites/TradeSecret
python cli.py apply plans\<最新json>.json https://danfoss.sharepoint.com/sites/TradeSecret --apply

# 验证
python cli.py verify <测试邮箱> https://danfoss.sharepoint.com/sites/TradeSecret
```

**第三步**：推回 apply 输出。判读：
- 单收件人链接被 DELETE 成功 → 单人链接自动清理打通
- 多人链接走 DELETE+invite 成功 → 多人链接自动清理打通（注意链接 URL 会变）
- 仍失败 → 确认链接只能手动，与组同等对待（你的猜测成立）

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 11 回复"` → `git push`）

(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py apply plans\20261130T023345_d19c0b.json https://danfoss.sharepoint.com/sites/TradeSecret --apply
================================================================
正式执行        zhangzhifeng@danfoss.com  (20261130T023345_d19c0b)
2026-11-30 10:36:10,736 INFO    [AUTH] Loading token cache: C:\Python_Projects\Pi\Pi-Trade-Secret\.cache\msal_cache.bin
2026-11-30 10:36:11,180 INFO    [AUTH] Attempting silent authentication (scopes=['Sites.Read.All'])...
2026-11-30 10:36:11,180 INFO    [AUTH] Token acquired (audience=00000003-0000-0000-c000-000000000000, user=yong.hu@danfoss.com).
    1. [OK    ] delete_role_assignment             /sites/TradeSecret/Trade Secret Library/Confidential/Test_Permission.docx (HTTP 200)
    2. [OK    ] delete_role_assignment             /sites/TradeSecret/Trade Secret Library/Internal (HTTP 200)
    3. [OK    ] delete_role_assignment             /sites/TradeSecret/Trade Secret Library/Public (HTTP 200)
2026-11-30 10:36:13,855 INFO    [AUTH] Attempting silent authentication (scopes=['https://danfoss.sharepoint.com/.default'])...
2026-11-30 10:36:13,856 INFO    [AUTH] Token acquired (audience=00000003-0000-0ff1-ce00-000000000000, user=yong.hu@danfoss.com).
    4. [FAILED] remove_site_group_member           Trade Secret Owners — HTTP 403 for /sites/TradeSecret/_api/web/sitegroups(3)/users/removebyloginname(@v): {"error":{"code":"-2147024891, System.UnauthorizedAccessException","message":{"lang":"en-US","value":"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))"}}}（403=令牌无写作用域，需要管理员同意 Files.ReadWrite）
    5. [DRY-RUN] skip_system_group                  Limited Access System Group For List 66d491e7-961a-4103-bf06-f9fa351f66cb 系统管理组，不可手动移除
    6. [DRY-RUN] skip_system_group                  Limited Access System Group For Web 59b88f73-04fc-4796-ba10-7da00955d81d 系统管理组，不可手动移除
    7. [DRY-RUN] skip_system_group                  SharingLinks.b60d8eb1-9621-4b4d-881d-c01c487978de.Flexible.f4604d7f-45b5-4497-998e-60058948d45f 系统管理组，不可手动移除
2026-11-30 10:36:15,793 WARNING [APPLY] PATCH recipients rejected (400); falling back to revoke + re-invite
    8. [FAILED] update_sharing_link_recipients     /sites/TradeSecret/Trade Secret Library/Confidential — HTTP 400 for /v1.0/drives/b!uYewc-mCeEq2cYTW8Jf-C3OPuFn8BJZHuhB9oAlV2B3nkdRmGpYDQb8G-fo1H2bL/items/01S4KOHXNRRYG3MIMWJVFYQHOADREHS6G6/invite: {"error":{"code":"BadRequest","message":"Invalid OData type specified: \"microsoft.graph.sharingRecipient\".","innerError":{"date":"2026-11-30T02:36:18","request-id":"ed04c94c-f87a-469e-a51a-25b3c6939...（400=请求参数/格式问题，权限可能已通过——检查 id 有效性）
2026-11-30 10:36:17,900 INFO    [APPLY] {"operation_id": "20261130T023345_d19c0b", "target_email": "zhangzhifeng@danfoss.com", "executed": 5, "ok": 3, "failed": 2, "skipped": 3, "apply_changes": true}
================================================================
执行 5 项: 成功 3 / 失败 2 / 跳过 3
  [失败] remove_site_group_member Trade Secret Owners: HTTP 403 for /sites/TradeSecret/_api/web/sitegroups(3)/users/removebyloginname(@v): {"error":{"code":"-2147024891, System.UnauthorizedAccessException","message":{"lang":"en-US","value":"Access is denied. (Exception from HRESULT: 0x80070005 (E_ACCESSDENIED))"}}}
  [失败] update_sharing_link_recipients /sites/TradeSecret/Trade Secret Library/Confidential: HTTP 400 for /v1.0/drives/b!uYewc-mCeEq2cYTW8Jf-C3OPuFn8BJZHuhB9oAlV2B3nkdRmGpYDQb8G-fo1H2bL/items/01S4KOHXNRRYG3MIMWJVFYQHOADREHS6G6/invite: {"error":{"code":"BadRequest","message":"Invalid OData type specified: \"microsoft.graph.sharingRecipient\".","innerError":{"date":"2026-11-30T02:36:18","request-id":"ed04c94c-f87a-469e-a51a-25b3c6939...
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py verify zhangzhifeng@danfoss.com https://danfoss.sharepoint.com/sites/TradeSecret

2026-11-30 10:37:07,742 INFO    [AUTH] Loading token cache: C:\Python_Projects\Pi\Pi-Trade-Secret\.cache\msal_cache.bin
2026-11-30 10:37:08,161 INFO    [AUTH] Attempting silent authentication (scopes=['Sites.Read.All'])...
2026-11-30 10:37:08,167 INFO    [AUTH] Token acquired (audience=00000003-0000-0000-c000-000000000000, user=yong.hu@danfoss.com).
2026-11-30 10:37:08,782 INFO    [AUTH] Attempting silent authentication (scopes=['https://danfoss.sharepoint.com/.default'])...
2026-11-30 10:37:08,788 INFO    [AUTH] Token acquired (audience=00000003-0000-0ff1-ce00-000000000000, user=yong.hu@danfoss.com).
2026-11-30 10:37:10,518 INFO    [SCAN] site=Trade Secret libraries=2
2026-11-30 10:37:12,386 INFO    [SCAN] library 'Documents' items=2 unique=False
2026-11-30 10:37:14,616 INFO    [SCAN] library 'Trade Secret Library' items=114 unique=True
2026-11-30 10:37:22,642 INFO    [SCAN] site groups=11
2026-11-30 10:37:23,496 INFO    [SCAN] delta map 'Documents': 3 entries
2026-11-30 10:37:24,781 INFO    [SCAN] delta map 'Trade Secret Library': 98 entries
2026-11-30 10:37:36,389 INFO    [SCAN] done run=20261130T023707_832a87 status=success objects=119 unique=13 requests=37
2026-11-30 10:37:36,417 INFO    [VERIFY] zhangzhifeng@danfoss.com residual=True after={'direct_grants': 0, 'real_group_memberships': 1, 'link_recipient': 0, 'link_owner': 0}
================================================================
验证        zhangzhifeng@danfoss.com
清除前      {'direct_grants': 3, 'real_group_memberships': 1, 'link_recipient': 1, 'link_owner': 0}
清除后      {'direct_grants': 0, 'real_group_memberships': 1, 'link_recipient': 0, 'link_owner': 0}
复扫        20261130T023707_832a87 (success, 37 请求)
结论        仍有残留：
  [组成员]   Trade Secret Owners
================================================================
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret>   

组成员的权限我没有手动移除