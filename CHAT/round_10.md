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

