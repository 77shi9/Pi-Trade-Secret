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

