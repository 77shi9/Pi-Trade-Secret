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




(ts-governance) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python probes\permission_write_probe.py https://danfoss.sharepoint.com/sites/TradeSecret
2026-12-08 11:17:09,172 INFO    [AUTH] Loading token cache: C:\Python_Projects\Pi\Pi-Trade-Secret\.cache\msal_cache.bin
2026-12-08 11:17:09,682 INFO    [AUTH] Attempting silent authentication (scopes=['Sites.Read.All'])...
2026-12-08 11:17:09,691 INFO    [AUTH] Token acquired (audience=00000003-0000-0000-c000-000000000000, user=yong.hu@danfoss.com).
2026-12-08 11:17:10,867 INFO    [PASS] W0 | id=01S4KOHXL4JXZSUIQNHBHIZRCQQF5ADS4J
2026-12-08 11:17:11,844 INFO    [PASS] W1 | permission id: aTowIy5mfG1lbWJlcnNoaXB8eHVndWlmYW5nQGRhbmZvc3MuY29t
2026-12-08 11:17:12,736 INFO    [PASS] W2 | permission aTowIy5mfG1lbWJlcnNoaXB8eHVndWlmYW5nQGRhbmZvc3MuY29t found
2026-12-08 11:17:13,461 INFO    [PASS] W3 | 授权已回收

======================================================================
W0  PASS   解析测试文件 Graph id
W1  PASS   POST /invite 创建只读授权
W2  PASS   确认授权已存在（读回验证）
W3  PASS   DELETE 回收授权（恢复原状）
======================================================================
判读: ✅ Graph 写路径可用（invite/patch/delete 均可自动化）
结果已写入 C:\Python_Projects\Pi\Pi-Trade-Secret\results\permission_write_probe_results.json