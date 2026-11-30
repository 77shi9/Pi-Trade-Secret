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

