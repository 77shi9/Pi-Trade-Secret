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

