# Round 07 — 2026-11-27

## Round 06 结果判读（重要里程碑 ✅）

```
清除前  real_group_memberships: 1   (TS-L2)
清除后  real_group_memberships: 0
```

**第一次生产环境闭环实证成功**：你在网页上手动移除 TS-L2 组成员 →
verify 复扫 → 系统精确检测到状态变化。这正是论文"清权 → 验证"闭环的
核心证据。剩余的 3 处直接授权 + 1 条链接仍显示为残留——**正确行为**
（写权限被租户拦截，自动清理待管理员同意；或你点 plan 里的深链接手动清）。

系统组（Limited Access/SharingLinks.*）已从 verify 残留详情中排除（噪音）。

## Pi 做了什么（v7.0 = M4 快照与前后对比）

1. **`query/snapshot.py` 模块**（模块化接口，前端直接可用）：
   - `create_snapshot(conn, trigger)` — 把当前状态落盘（append-only）
   - `list_snapshots(conn)` — 历史列表
   - `diff_snapshots(conn, a, b, email)` — 移除/新增/变化三类变更集，
     支持按邮箱筛选（**前端"清理前后变化"页面的数据源**）
2. **verify 升级**：每次验证自动生成 before/after 两个快照，
   之后 `snapshot diff --email x@x.com` 就能看到精确变化清单
3. **CLI**：`python cli.py snapshot create|list|diff`
4. 43 个测试全过（含 verify 集成测试：模拟移除 → diff 检出 1 行移除）

## 需要你（公司电脑）

```powershell
git pull

# 处理 xuguifang 的剩余残留（方案 A：手动点深链接，今天就能做完）
python cli.py plan xuguifang@danfoss.com
#  按输出的 4 个"手动入口"链接，在浏览器删除 3 处直接授权 + 1 条链接里的他

# 然后一键验证（自动生成前后快照）
python cli.py verify xuguifang@danfoss.com https://danfoss.sharepoint.com/sites/TradeSecret

# 查看前后变化明细（这就是未来前端"变化页"的数据）
python cli.py snapshot diff --email xuguifang@danfoss.com

# 推回结果
git add CHAT
git commit -m "round 07 回复"
git push
```

> 预期：verify 显示 residual=False（零残留）+ diff 显示
> 移除 3 行 role_assignment + 1 行 sharing_link。
> 这是完整的"发现→清除→验证→留痕"案例，论文核心章节的直接素材。

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 07 回复"` → `git push`）

ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py plan xuguifang@danfoss.com
================================================================
清除方案    xuguifang@danfoss.com  (20261130T013445_78c21e)
数据源      扫描 20261127T071414_e7e912
操作        7 项，其中可自动执行 4 项（需写权限），带手动链接 4 项
    1. delete_role_assignment             [graph ] /sites/TradeSecret/Trade Secret Library/02_NPD write
        手动入口: https://danfoss.sharepoint.com/sites/TradeSecret/_layouts/15/user.aspx?obj=%7B66d491e7-961a-4103-bf06-f9fa351f66cb%7D,288,LISTITEM&List=%7B66d491e7-961a-4103-bf06-f9fa351f66cb%7D
    2. delete_role_assignment             [graph ] /sites/TradeSecret/Trade Secret Library/Automatic File Categorization write
        手动入口: https://danfoss.sharepoint.com/sites/TradeSecret/_layouts/15/user.aspx?obj=%7B66d491e7-961a-4103-bf06-f9fa351f66cb%7D,15,LISTITEM&List=%7B66d491e7-961a-4103-bf06-f9fa351f66cb%7D
    3. delete_role_assignment             [graph ] /sites/TradeSecret/Trade Secret Library/Confidential/Test_Permission.docx read
        手动入口: https://danfoss.sharepoint.com/sites/TradeSecret/_layouts/15/user.aspx?obj=%7B66d491e7-961a-4103-bf06-f9fa351f66cb%7D,35,LISTITEM&List=%7B66d491e7-961a-4103-bf06-f9fa351f66cb%7D
    4. skip_system_group                  [-     ] SharingLinks.ad5161b1-081a-403e-9819-b726cee977c9.Flexible.09ce0264-a0ca-4890-8497-838c3c021684 系统管理组，不可手动移除
    5. skip_system_group                  [-     ] Limited Access System Group For List 66d491e7-961a-4103-bf06-f9fa351f66cb 系统管理组，不可手动移除
    6. skip_system_group                  [-     ] Limited Access System Group For Web 59b88f73-04fc-4796-ba10-7da00955d81d 系统管理组，不可手动移除
    7. update_sharing_link_recipients     [graph ] /sites/TradeSecret/Trade Secret Library/Automatic File Categorization ['read']
        手动入口: https://danfoss.sharepoint.com/sites/TradeSecret/_layouts/15/user.aspx
================================================================
提示: 无写权限时，按『手动入口』链接在浏览器执行；完成后运行 verify 验证零残留
方案已写入 plans\20261130T013445_78c21e.json
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py verify xuguifang@danfoss.com https://danfoss.sharepoint.com/sites/TradeSecret
2026-11-30 09:36:49,846 INFO    [AUTH] Loading token cache: C:\Python_Projects\Pi\Pi-Trade-Secret\.cache\msal_cache.bin
2026-11-30 09:36:50,338 INFO    [AUTH] Attempting silent authentication (scopes=['Sites.Read.All'])...
2026-11-30 09:36:50,811 INFO    [AUTH] Token acquired (audience=00000003-0000-0000-c000-000000000000, user=yong.hu@danfoss.com).
2026-11-30 09:36:51,548 INFO    [AUTH] Attempting silent authentication (scopes=['https://danfoss.sharepoint.com/.default'])...
2026-11-30 09:36:52,068 INFO    [AUTH] Token acquired (audience=00000003-0000-0ff1-ce00-000000000000, user=yong.hu@danfoss.com).
2026-11-30 09:36:53,943 INFO    [SCAN] site=Trade Secret libraries=2
2026-11-30 09:36:56,069 INFO    [SCAN] library 'Documents' items=2 unique=False
2026-11-30 09:36:59,094 INFO    [SCAN] library 'Trade Secret Library' items=114 unique=True
2026-11-30 09:37:07,843 INFO    [SCAN] site groups=10
2026-11-30 09:37:09,053 INFO    [SCAN] delta map 'Documents': 3 entries
2026-11-30 09:37:10,431 INFO    [SCAN] delta map 'Trade Secret Library': 98 entries
2026-11-30 09:37:19,558 INFO    [SCAN] done run=20261130T013649_644e31 status=success objects=119 unique=9 requests=32
2026-11-30 09:37:19,587 INFO    [VERIFY] xuguifang@danfoss.com residual=True after={'direct_grants': 2, 'real_group_memberships': 0, 'link_recipient': 1, 'link_owner': 0}
================================================================
验证        xuguifang@danfoss.com
清除前      {'direct_grants': 3, 'real_group_memberships': 0, 'link_recipient': 1, 'link_owner': 0}
清除后      {'direct_grants': 2, 'real_group_memberships': 0, 'link_recipient': 1, 'link_owner': 0}
复扫        20261130T013649_644e31 (success, 32 请求)
结论        仍有残留：
  [直接授权] folder:/sites/TradeSecret/Trade Secret Library/02_NPD (write)
  [直接授权] folder:/sites/TradeSecret/Trade Secret Library/Automatic File Categorization (write)
  [链接]     /sites/TradeSecret/Trade Secret Library/Automatic File Categorization view/users
================================================================
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python cli.py snapshot diff --email xuguifang@danfoss.com
对比      #1 (2026-11-30T01:36:49+00:00) → #2 (2026-11-30T01:37:19+00:00)
筛选      xuguifang@danfoss.com
摘要      移除 1 / 新增 0 / 变化 0
  [移除] role_assignment /sites/TradeSecret/Trade Secret Library/Confidential/Test_Permission.docx  xuguifang@danfoss.com  read
(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> 


组成员权限我手动移除，但是单独的文件权限和links权限我没有处理，这是需要自动化一键处理的部分
