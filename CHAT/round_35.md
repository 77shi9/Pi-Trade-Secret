# Round 35 — v14.5 权限写路径实测（判定"组权限自动化"可行性）

## Pi 做了什么

**修正上轮结论**："无法控制某个组对某个文件的权限"过于绝对——
Graph item 权限**删除**已多次 200 实证，**创建（invite）**只差一次实测。

新增 `probes/permission_write_probe.py`（自动净零测试）：
1. 在 Test_Permission.docx 上**临时授予** xuguifang 只读权限
   （POST /invite，不发邮件、要求登录）
2. 读回确认授权存在
3. **立即 DELETE 回收**——净效果为零

## 希望得到什么（公司电脑）

```powershell
git pull
python probes\permission_write_probe.py https://danfoss.sharepoint.com/sites/TradeSecret
# 结果推回：
git add results
git commit -m "round 35 回复"
git push
```

**判读**：
- W1 返回 **200 + permission id** → ✅ **Graph 写路径完全可用**——
  "控制组/用户对文件夹的权限（只读）"立即可自动化，
  下一步直接开发"规则驱动的批量权限设置"功能
- W1 返回 **403** → 该操作需管理员同意，SP 组路径维持手动清单方案

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 35 回复"` → `git push`）

python probes\permission_write_probe.py https://danfoss.sharepoint.com/sites/TradeSecret
usage: permission_write_probe.py [-h] [--drive DRIVE] [--rel REL] [--email EMAIL] [--json-out JSON_OUT] [--verbose]
permission_write_probe.py: error: unrecognized arguments: https://danfoss.sharepoint.com/sites/TradeSecret