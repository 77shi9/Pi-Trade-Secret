# S3 Scope Governance — 目标与方向（对齐文档）

## 最终目标

输入一个成员的邮箱 → 系统给出他在 TradeSecret 站点文档库中的全部访问来源
（站点组 / 单独授权 / 分享链接）→ 一键剔除 → 自动验证零残留。

两层价值：

- **治理**：离职/调岗人员清权闭环（查询 → 剔除 → 验证）
- **研究**：证明基于 Permission Scope 的两阶段扫描模型优于全对象遍历模型。
  旧项目 `Trade-Secret-TS-Governance-main` 保留为性能对照基准。

## 技术路线（已锁定）

1. **权限模型**：以 `HasUniqueRoleAssignments` 为分界。Phase 1 只发现作用域
   （ObjectId / Path / Type / UniqueFlag），Phase 2 只对独立权限对象展开
   People / Groups / Links。不再逐文件读权限。
2. **技术栈**：Python 3.11 + msal + stdlib urllib + SQLite；后期 FastAPI + Vue3。
3. **API 分工**：REST 负责作用域发现、roleassignments 展开、组管理、清除写操作；
   Graph 负责共享链接、用户画像、M365 组成员。
4. **工程形态**：CLI 先行出数据；**dry-run 是默认，`--apply` 才执行写操作**；
   一切写操作入审计日志。

## 运行模型（v6.0 定稿，用户确认）

分层执行：盘点优先 + 手动辅助 + 可选升级。

| 层 | 内容 | 前提 | 状态 |
| --- | --- | --- | --- |
| 层 1 | scan / query / plan（含手动深链接）/ verify 只读闭环 | Site Owner + Sites.Read.All（已有） | ✅ 今天可用 |
| 层 2 | 文件/链接级自动清除（Graph 写） | 一次管理员同意 Files.ReadWrite（租户已禁用户级同意） | 待管理员支持 |
| 层 3 | 组移除/站点级 roleassignment 自动化 | Sites.Selected + 自建 App（单站点） | 不做（组量小，手动+深链接） |

关键实证（m3_probe，见 results/）：REST/Graph 写全部 403；
租户禁用用户级同意（Files.ReadWrite 也需管理员审批）；
组成员读取不受限（保留组成员清单）。

## 交付物

1. **治理系统**：scan → query → plan → apply → verify 闭环
2. **研究数据**：新旧模型同站对照（API 请求数 / 墙钟时间 / 权限读取数）
3. **Web 界面**（M5/M6）：FastAPI 读 SQLite + Vue3/Element Plus + ECharts

## 验收标准

1. 输入邮箱，10 秒内返回三类授权完整清单（离线查 SQLite，不调 API）
2. `apply` 后 `verify` 显示该用户站点内零残留（组 / 直接授权 / 指定人链接）
3. 新扫描器请求数显著低于旧 FullAudit（具体倍数 = 站点实测继承率）
4. SQLite 是唯一事实源；报告可离线复现；写操作可回溯审计

## 边界（不做）

- **权限边界（用户已确认）**：仅单站点（TradeSecret），仅 Site Owner 级权限；
  不申请任何租户级/跨站点权限（Sites.FullControl.All 等已被拒绝且移除）。
  写操作唯一可选的用户级同意是 Files.ReadWrite（范围＝有权访问的文件）；
  若拒绝则降级为手动清单模式（只读＋输出执行清单）。
- Entra 全局身份治理、全租户访问体系
- Anyone 链接的单人剔除（技术不可行，标记人工决策）
- M365/Entra 组成员自动移除 → 输出建议清单，人工执行（已确认）
- 实时监控、告警、多站点并发（Schema 留 `site_id` 可扩展）

## 里程碑

| 阶段 | 内容 | 状态 |
| --- | --- | --- |
| M0 | 骨架 + 租户端点验证（唯一需要登录的节点） | ✅ 完成（m0 + m0b） |
| M1 | 两阶段扫描器 + Scope 数据库 | ✅ 完成（v3.0，生产验证） |
| M2 | 邮箱 → 授权清单查询 | ✅ 完成（v4.0，生产验证） |
| M3 | plan / apply / verify 清除闭环 | ✅ 完成（v5.0–v7.5，生产验证） |
| M4 | 新旧模型对照（论文数据） | 部分（继承率 92.4% / 请求量已实测） |
| — | **Base 1.0 基线**（全部核心能力生产验证） | ✅ **2026-11-30 定版** |
| M5/M6 | FastAPI + Vue3 前端（数据稳定后） | ✅ 完成（pure-admin 底座，11 页面） |
| — | **Base Fullstack 定版**（后端+API+前端完整平台） | ✅ **2026-12-09**（tag: base-fullstack） |

已确认（2026-11-26）：最终目标一、M365 组按建议输出二、前端后置三。
