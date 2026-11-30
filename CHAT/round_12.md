# Round 12 — 2026-11-27

## Round 11 判读 —— 写权限最终定论

| 层 | 结果 | 定论 |
| --- | --- | --- |
| 文件/文件夹直接授权（Graph DELETE） | 3× HTTP 200（含新建 Internal/Public 文件夹） | ✅ **全自动，稳定复现** |
| 站点组成员移除（REST POST） | 403 复现 | 🔴 **手动（定论）**——工具输出带深链接的清单 |
| 链接收件人（PATCH） | 400 定论（端点限制） | ⚠️ 走回退链 |
| 链接回退：DELETE + invite | DELETE 成功，invite 差一步 | **v7.5 已修**——invite 的 recipients 用纯 {email} 对象（错误信息直接指出了格式） |

扫描还捕获了你的测试环境变化：unique 9→13（新建 Internal/Public 文件夹
带独立权限）、新 SharingLinks 系统组——全部正常入账。

组成员你没手动清是符合预期的：verify 显示 `real_group_memberships: 1`
（Trade Secret Owners）——这就是组层的"待手动清单"形态。

## Pi 做了什么（v7.5）

修复 invite 请求体格式（错误信息指出的正是这个）。43 个测试全过。

## 需要你（公司电脑）—— 最后一次：验证链接自动清理

```powershell
git pull

# 1. 重新生成方案（只剩 zhangzhifeng 的链接收件人更新）
python cli.py plan zhangzhifeng@danfoss.com

# 2. 执行（PATCH 400 后会自动走 DELETE + invite）
python cli.py apply plans\<最新json>.json https://danfoss.sharepoint.com/sites/TradeSecret --apply

# 3. 验证
python cli.py verify zhangzhifeng@danfoss.com https://danfoss.sharepoint.com/sites/TradeSecret
python cli.py snapshot diff --email zhangzhifeng@danfoss.com

# 4. 推回
git add CHAT
git commit -m "round 12 回复"
git push
```

**判读**：
- invite 成功 → 链接自动清理打通（注意：链接 URL 会变，剩余收件人
  yong.hu 需要用新链接访问——如有影响请说明，可改为"仅撤销不重建"）
- **预期最终状态**：direct_grants 0 / link_recipient 0，仅剩组残留
  （手动层，符合定论）→ zhangzhifeng 成为"全自动清理+组手动"的完整案例

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 12 回复"` → `git push`）

