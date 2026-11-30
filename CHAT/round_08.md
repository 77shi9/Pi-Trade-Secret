# Round 08 — 2026-11-27

## Round 07 结果判读（又一步闭环实证 ✅）

你手动清了 Test_Permission.docx 的授权，系统精确检出：
```
清除前 direct_grants: 3 → 清除后: 2
snapshot diff: 移除 1 行（role_assignment ... Test_Permission.docx ... read）
```

剩余残留（都是需要写权限才能自动清的）：
- 02_NPD 文件夹 write
- Automatic File Categorization 文件夹 write
- Automatic File Categorization 的 view/users 链接（收件人含 xuguifang）

**关于"为什么单独文件权限和 links 不自动清理"**：自动清理代码已完整
（plan→apply，Graph DELETE/PATCH 全部带好了 permission_id 和 item id），
唯一缺的是写权限——租户把用户级同意也禁用了，必须一次管理员同意
`Files.ReadWrite`。拿到同意后 `apply --apply` 就是真正的一键。

## Pi 做了什么（v7.1）——回应你"链接不够清晰"的反馈

1. **plan 新增 [行动指南] 段**（输出的最后，一眼可执行）：
   - 只列需要动手的操作（跳过系统组等噪音）
   - 每项一条**最优链接** + 该页要做的操作说明
   - **链接带 `userFilter` 参数**：打开权限页自动过滤到目标人员
     （`user.aspx?...&userFilter=xuguifang%40danfoss.com&p=true`），
     不用在页面里翻找
   - 末尾直接给出收尾命令（verify + snapshot diff）
2. Windows GBK 控制台兼容（不再因特殊字符崩溃）
3. 43 个测试全过

## 需要你（公司电脑）

```powershell
git pull
python cli.py plan xuguifang@danfoss.com
```

看新的 [行动指南] 段——按 3 条链接逐页清理剩余残留（链接已按人员过滤），
然后：

```powershell
python cli.py verify xuguifang@danfoss.com https://danfoss.sharepoint.com/sites/TradeSecret
python cli.py snapshot diff --email xuguifang@danfoss.com
git add CHAT && git commit -m "round 08 回复" && git push
```

**预期：residual=False + diff 移除 4 行 = 第一个完整零残留案例。**

> 同时建议：向管理员申请一次 `Files.ReadWrite`（delegated，数据边界=
> 你有权访问的文件）。同意后同类清理全部变成 `apply --apply` 一键。

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 08 回复"` → `git push`）

