# Round 15 — 2026-11-30

## Round 14 大规模扫描判读（BPHE RDE Engineering：202,742 对象）

实测：继承率 99.95%，权限读取仅 100 次（作用域模型兑现）；
但耗时 74.5 分钟（1359 请求），状态 partial（50 错误）。

## 性能解剖：id 解析占绝对大头

| 阶段 | 请求数 | 说明 |
| --- | --- | --- |
| 文件枚举 | ~203 | 每页 1000 条，高效 |
| **id 映射（delta）** | **~1014** | 为 101 个作用域翻遍 20 万对象——不划算 |
| 组 + 成员 | ~112 | 逐组查询（端点无联查，结构限制） |
| 权限读取 | ~100 | 仅独立作用域 |
| 平均延迟 | 3.3 秒/请求 | 异常（对照站点 0.9 秒）——疑似限流退避注水 |

## v9.0 修正方案：惰性 id 解析（Pi 分析，详见对话）

- 废弃全量 delta，只为独立作用域按路径寻址（101 请求替代 1014 页）
- 混合阈值：独立作用域 > 300 时自动切回全量 delta
- 风险已评估：路径特殊字符（错误报告兜底）、作用域多时反转（阈值兜底）
- 附带修复：继承率 99.95% 显示为 100.0% 的舍入问题

## 需要你（公司电脑）——诊断数据采集

```powershell
git pull

# 1. 最近一次扫描的分阶段耗时 + 错误详情（关键：确认 50 个错误的性质）
python -c "import sqlite3,json; c=sqlite3.connect('data/governance.sqlite3'); c.row_factory=sqlite3.Row; r=c.execute('SELECT stats_json, errors_json FROM scan_runs ORDER BY started_at DESC, rowid DESC LIMIT 1').fetchone(); s=json.loads(r['stats_json']); print(json.dumps({'stage_seconds': s.get('stage_seconds'), 'errors': json.loads(r['errors_json'])[:10]}, ensure_ascii=False, indent=2))"

# 2. 站点当前状态概览（是否有漏读权限的作用域）
python cli.py status

# 3. 推回
git add CHAT
git commit -m "round 15 回复"
git push
```

判读目标：
- stage_seconds 验证"id 解析占大头"的推断
- errors 类型分布决定修复方向（429 限流 / 超时 / 404）

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 15 回复"` → `git push`）

