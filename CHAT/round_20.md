# Round 20 — v11.0 P1：治理常态化完成

## Pi 做了什么

三个 PowerShell 脚本（均通过语法校验）：

1. **scripts/weekly_scan.ps1** —— 每周作业：
   全量扫描 → 快照（append-only）→ prune 旧快照（保留 26 个 ≈ 半年）
   日志自动落 `output\weekly\`（保留最近 26 份）
2. **scripts/install_schedule.ps1** —— 一键注册 Windows 计划任务
   （默认每周一 07:00；幂等，重复运行安全；无需管理员）
3. **scripts/uninstall_schedule.ps1** —— 删除任务

README 已加"常态化运行"章节。

**意义**：从此每次周一早上你开机后，系统自动完成
扫描 → 快照 → 清理，时间线数据自动积累——
变化对比页和审计追溯从此有持续的数据供给。

## 希望得到什么（公司电脑）

```powershell
git pull
# 1. 检查脚本顶部参数（SiteUrl 当前默认 BPHE，按需改为 TradeSecret）
notepad scripts\weekly_scan.ps1

# 2. 注册计划任务（每周一 07:00）
powershell -ExecutionPolicy Bypass -File .\scripts\install_schedule.ps1

# 3. 立即手动测试一次（验证整条链路）
schtasks /Run /TN "s3scope weekly scan"
# 等 ~15 分钟后查看日志和前端：
#   notepad output\weekly\weekly_<最新>.log
#   python -m server  → 仪表盘应显示新扫描记录和快照
```

确认无问题后把结果贴回回复区。**注意**：脚本顶部 `$SiteUrl` 默认是
BPHE，如果想先在 TradeSecret 上跑，改成 TradeSecret 的 URL 即可。

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 20 回复"` → `git push`）

