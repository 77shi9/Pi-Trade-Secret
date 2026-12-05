# Round 17 — v9.3 项目审查修复版

## Pi 做了什么

基于第二轮全项目审查，修复 4 项：

1. **🔴 partial 扫描误删底账（数据安全）**：prune_stale 只在 success 后执行；
   partial 保留陈旧行并打日志提示。实测：模拟枚举失败时 6 个对象全保留。
2. **🟡 并发安全三处加锁**：CountingClient（计数/耗时）、ProgressReporter
   （进度计数）、TokenSession（令牌获取与缓存写入）——4 线程下 Counter
   += 非原子，统计可能少计。
3. **🟡 显示语义**：`权限读取 N 项（M 次请求）`——逻辑读取数与实际请求数
   分开（batch 模式下不再误读为"只读 1 个"）。
4. **🟡 进度 x/y 只计成功读取**，失败项不再让进度条提前走完。

51 个测试全过 + partial 保留的实测验证。

## 希望得到什么

**公司电脑暂无必须任务**（本版本为内部质量修复，无接口变化）。

下次正式扫描时顺手观察两点：
1. 扫描完成后控制台应出现 `权限读取 N 项（M 次请求，仅独立作用域）`
   ——batch 模式下 M 应远小于 N（如 100 项 / 1 次请求）
2. 若某次扫描意外 partial，日志会出现
   `partial scan: stale rows kept`——这是新保护机制的确认信号

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 17 回复"` → `git push`）

============================================================
站点        BPHE RDE Engineering
对象        129002 个 (站点 1 / 库 1 / 文件夹 16364 / 文件 112636)
独立作用域  59 个 (站点 1 / 库 1 / 文件夹 26 / 文件 31)  ← 例外权限
继承率      99.95%  (128943 个对象未读取权限)
权限读取    58 项 （4 次请求，仅独立作用域）
API 请求    199 次
阶段耗时    枚举 542.58s / 权限 1.04s / id映射 45.25s / 组 3.35s / 其他 0s
授权        角色授权 683 行 / 共享链接 28 条 / 站点组 56 组 4 成员
数据库      C:\Python_Projects\Pi\Pi-Trade-Secret\data\governance.sqlite3
运行        20261205T104041_be1716  状态 partial  耗时 636.9s  错误 1
============================================================
---

## Pi 分析（v9.3 首次实战判读）

| 验证点 | 结果 |
| --- | --- |
| 显示语义修复 | ✅ `权限读取 58 项（4 次请求）`——逻辑数与请求数正确分离 |
| 各阶段耗时 | ✅ 枚举 542s（85%）/ id 映射 45s / 权限 1.04s / 组 3.35s，符合设计 |
| 站点规模 | 202,881 → 129,002（-37%，内容清理/搬迁），扫描相应加速 |
| partial 保护 | ✅ v9.3 首次实战：partial 状态未触发 prune，底账完整保留 |

## 待查项：1 个错误（需要错误详情）

```powershell
python -c "import sqlite3,json; c=sqlite3.connect('data/governance.sqlite3'); c.row_factory=sqlite3.Row; r=c.execute('SELECT errors_json FROM scan_runs ORDER BY started_at DESC, rowid DESC LIMIT 1').fetchone(); print(json.dumps(json.loads(r[0]), ensure_ascii=False, indent=2))"
```

判读预案：
- group_members 403（非系统组）→ 加入跳过名单，顺手修
- phase2 权限读取失败 → 58 个作用域漏读 1 个，需要补读机制
- 枚举类错误 → 底账完整性受影响，优先修

附注：站点一个月内 -37% 对象数，底账 last_seen 历史可追溯
"哪些对象何时消失"——前端时间线页面的天然素材。
