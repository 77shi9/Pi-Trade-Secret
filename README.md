# s3scope — SharePoint Permission Scope Governance

> **Base Fullstack（基础全栈版本，2026-12-09 定版，tag: `base-fullstack`）**
> 后端治理引擎 + FastAPI 服务层 + 现代化前端（pure-admin 底座、11 页面、
> 设计系统 v2、全局站点选择器）三者齐备的首个完整全栈版本。
> 回滚锚点：`git checkout base-fullstack`。详见 RELEASE_LOG.txt。


> **Base 3.0（2026-12-05 定版，tag: base-3.0）**
> 在 Base 1.0 基础上新增大规模生产能力，全部经 BPHE 工程站点（202,881 对象）生产验证：
> ① 大规模扫描：20 万文件 14.6 分钟 / 317 请求（传统模型需 20 万+ 次）
> ② 权限获取 $batch 合并：100 项权限 → 6 次批量请求（1.07 秒）
> ③ 惰性 id 解析 + 组成员并发（68 秒 / 2.6 秒）
> ④ 分阶段耗时统计与实时进度报告（枚举/权限/id 映射/组）
> ⑤ 中断容错实测：partial 不误删底账，重扫自动恢复
> ⑥ 质量加固：partial-prune 数据安全修复、线程安全锁、显示语义修正
> Base 1.0 → Base 3.0 演进：74.5 分钟 → 14.6 分钟（-80%），请求 1359 → 317（-77%）

> **Base 1.0（2026-11-30 定版，tag: base-1.0）**
> 生产验证的基线能力：两阶段作用域扫描（92.4% 继承率实测）、邮箱→授权清单、
> 直接授权自动清理（Graph，无管理员权限）、链接/组清理（回退链/手动清单）、
> verify 零残留验证 + 快照前后对比。
> 完整清权案例：xuguifang（零残留）、zhangzhifeng（授权全自动+组手动）。
> Base 1.0 之后的功能演进以此基线为对照。

Trade Secret Governance S3 的后继项目：以 `HasUniqueRoleAssignments` 为分界的
两阶段权限扫描与治理闭环（发现作用域 → 只展开独立权限对象 → 邮箱查询 →
一键剔除 → 零残留验证）。

前身 `Trade-Secret-TS-Governance-main` 保留为性能对照基准，不再演进。
迁移资产：TokenSession（多受众 MSAL 认证）、白名单 HTTP 客户端模式、
快照 diff 概念、`PRAGMA user_version` 增量迁移纪律。

目标、边界与验收标准见 **GOALS.md**。

## 项目结构

```
s3scope/
├── cli.py                  # scan / query / plan / apply / undo / verify / snapshot / prune / zone / status / dump
├── core/                   # auth (TokenSession) + http (ScHttpClient) + parse
├── scan/                   # Phase 1 作用域发现 + Phase 2 独立对象展开 + 落库 + 实时进度
├── query/                  # 成员授权清单 / 文件反查 / 例外权限树 / 快照 diff / 分享链接解析
├── compliance/             # 白名单敏感区管理 + baseline/live 合规核查 + 历史趋势 + 违规清理方案
├── remediate/              # plan / selective / apply（dry-run 默认）/ undo 撤销 / verify
├── store/                  # SQLite schema v7（迁移前自动备份、多站点键隔离、内置只读视图）+ 维护
├── server/                 # FastAPI 后端接口 + 后台扫描注册表 + 前端静态托管
├── web/                    # Vue 3 + Element Plus + ECharts 管理平台（pure-admin 底座，13 页面）
├── scripts/                # Windows 一键环境初始化与每周定时巡检脚本
├── probes/                 # 租户端点/写权限/增量探针脚本（m0 / m0b / m3_probe / incremental_probe）
├── results/                # 探针结果与扫描转储（证据存档）
├── plans/                  # 生成的清除方案 JSON
├── tools/                  # 辅助工具（console_smoke.py / build_ppt.py）
├── docs/                   # 用户手册（USER_GUIDE.md）与 UI 迭代指南
├── CHAT/                   # Pi 协作通道（round_NN.md + archive/）
└── tests/                  # 离线单元测试套件（158+ 用例，无需登录）
```

运行模型（三层，详见 GOALS.md）：层 1 只读闭环今天可用；层 2 文件/链接级
自动清除待一次管理员同意；组移除手动（深链接直达）。

## 当前状态：v22.5+ — 多站点全栈治理平台

| 组件 | 状态 |
| --- | --- |
| `core/auth.py` TokenSession（Graph + 站点资源双受众、静默优先、一次交互回退） | 完成 |
| `core/http.py` ScHttpClient（白名单 / 401 续期 / 429 退避 / `$batch` / 分页保护 / 写动词） | 完成 |
| `store/schema.py` Schema v7（多站点键隔离、迁移前自动备份、内置只读视图） | 完成 |
| `scan/` Phase 1 作用域发现 + Phase 2 独立对象展开 + 4 路并发 + 惰性 ID 解析 | 完成 |
| `query/` 成员清单 / 文件矩阵 / 例外权限树 / 快照 diff / OneNote 链接解析 | 完成 |
| `compliance/` 白名单敏感区 + baseline/live 核查 + 违规历史趋势 + 违规清理 | 完成 |
| `remediate/` 全量与勾选清理（dry-run 默认）/ 审计日志 / 反向 undo 撤销 / verify | 完成 |
| `server/` + `web/` FastAPI 服务层 + Vue3 管理平台（13 页面）+ GitHub Actions CI | 完成 |

## 快速开始

```powershell
conda activate s3scope

# 1. 扫描（首次会打开浏览器登录；生成 data/governance.sqlite3）
python .\cli.py scan https://<tenant>.sharepoint.com/sites/<site>

# 2. 数据库概况（离线，只读）
python .\cli.py status

# 3. 离线测试（无需登录）
python -m unittest discover -s tests -v
```

## 常态化运行（每周自动扫描）

```powershell
# 一次性注册（在公司电脑 PowerShell 中执行，默认每周一 07:00）
powershell -ExecutionPolicy Bypass -File .\scripts\install_schedule.ps1

# 立即手动测试一次
schtasks /Run /TN "s3scope weekly scan"
```

每周任务自动执行：全量扫描 → 快照（append-only）→ 清理旧快照（保留 26 个），
日志写在 `output\weekly\`。站点 URL / 保留数量在
`scripts\weekly_scan.ps1` 顶部参数处修改。删除任务：
`schtasks /Delete /TN "s3scope weekly scan" /F`。

## 依赖

`pip install -r requirements.txt`（msal 必需；pandas/openpyxl 自 M2 起使用）

## 版本约定

每次推送都是一个独立版本（Git tag），永不覆盖。检出任意历史版本：

```powershell
git fetch --tags
git tag -l              # 列出所有版本
git checkout v2.1        # 切换到指定版本
```

| 版本 | 内容 |
| --- | --- |
| v2.0 | M0 骨架：auth/http 核心、Scope 十二表、m0_validate |
| v2.1 | M0b 补测：真实库端点探针、minimalmetadata 分页修复 |
| v3.0 | M1 两阶段扫描器：scan/ + cli.py + parse（见 RELEASE_LOG.txt） |
| v3.1 | cli.py dump：数据库转结构化文本（便于粘贴分享） |
| v4.0 | M2 查询：cli.py query <email> 授权清单+清除建议（见 RELEASE_LOG.txt） |

之后：大版本对应里程碑（v3.0 = M1 扫描器、v4.0 = M2 查询、v5.0 = M3 清除闭环、v6.0 = M4 对照），小版本（v2.2…）为里程碑内的增量推送。
