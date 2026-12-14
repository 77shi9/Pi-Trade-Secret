# Round 46 — v20.0 白名单合规功能落地（受保护区域 + 允许名单 + 违规一键纠偏）

## 按确认的方案实现（1A + 2A + 3B + 4BA）

你确认的白名单方案已全部落地为 **v20.0**：

| 确认项 | 实现 |
| --- | --- |
| 1A 目录级 | `protected_zones` 表，区域 = 站点内一个目录（服务端相对路径） |
| 2A 组优先 | 允许名单支持 SP 组 / M365 组 / 例外个人；组成员自动展开判定；每项可覆写权限上限 |
| 3B L1+L2 | 四类违规自动检出 + 违规勾选生成清除方案（复用 M3 apply 引擎，dry-run 默认 + 二次确认） |
| 4BA 快扫+看板 | 每区域"实时核查"按钮（Graph 定向重读权限，秒级）+ Web 合规看板 + 仪表盘 KPI + 报告 JSON 导出；不含邮件/Teams 推送 |

## 核心概念

**区域（Zone）**：一个目录 + 两条规则——
- `max_role` 权限上限（read/write/owner）：名单内主体也不许超过
- `link_policy` 链接政策（none/people/any）

**四类违规**：
1. **名单外授权**（extra_principal）：不在名单内的人/组在区域内拿到权限（按角色定级：owner=严重 / write=高危 / read=中危）
2. **权限超标**（excess_role）：名单内主体权限超过上限
3. **违规链接**（disallowed_link）：违反链接政策，或"指定人链接"的收件人不在名单内
4. **不可核验盲区**（unverifiable）：**任何人链接（永远标红 critical）**、全组织链接、无法解析身份的授权——盲区永不静默

**两种核查模式**：
- **基线核查**（离线，毫秒级）：对照最新全量扫描底账
- **实时核查**（秒级）：Graph 实时重读区域作用域权限（不写底账，scan_runs 留 `scan_mode='zone'` 痕迹；站点级作用域无法实时读 REST 403，回退基线并明确提示）

**继承穿透**：区域目录若未断继承，自动沿 parent_path 向上找到有效作用域（库/站点）再判定；区域内每个独立权限对象单独核查。

**一键冻结**：新建区域后点"从当前权限导入"，现有主体连同其当前角色上限全部进名单——初始状态零违规，之后只盯增量（"先冻结、后盯增量"）。

**状态跨次保留**：核查每次全量替换违规清单，但你"已确认/已忽略"的项会在下次核查中原样保留（签名匹配），不会反复打扰。

## 工程落点

- **Schema v5**（增量迁移，旧库自动升级）：protected_zones / zone_allowlist / compliance_findings
- **compliance/ 新模块**：zones（CRUD+导入）/ engine（核查引擎）/ remediate（违规→方案，操作 schema 与 M3 完全一致，apply 执行器零改动）
- **API +15 端点**；**CLI** `python cli.py zone add|list|allow|import|check [--live]|findings|report [--json]`
- **前端第 12 页"白名单合规"**：KPI 行 + 区域管理（展开编辑名单）+ 违规清单（多选→方案预览→确认执行）+ 报告导出；仪表盘新增高危违规 KPI 卡
- **测试**：**103 个全过**（新增 24 个）；pyflakes 全清；前端构建通过（Compliance 页 22 kB）

## 已实证的行为（离线测试覆盖）

- 区域 CRUD、重复路径/非法政策拒绝
- 名单外授权检出（write→高危）+ 链接收件人比对（a@x.com、b@x.com 名单外→违规链接）
- 导入当前权限后 writer 不再报（冻结语义）；收件人入名单后违规归零
- 权限超标（名单内 write vs 上限 read → 中危 + excess_roles 明细）
- 组授权：名单加 `spgroup:3` 后组本身与组内成员（yong.hu）均不报
- 全站区域 + 政策变体（any：组织链接转"盲区"类）
- live 核查产出 scan_runs(zone) 行 + web 作用域回退提示
- 违规→方案：writer 授权→Graph 删除操作（p4/DRIVE1/g_sub 齐备）；链接按"剩余收件人"自动选 revoke 或 update
- API 全链路 + CLI 冒烟

## 希望得到什么（公司电脑）

```powershell
git pull
cd web; npm install; npm run build; cd ..
python -m server      # 根目录启动，浏览器 Ctrl+F5
```

### 验证清单（建议顺序）

1. **升级确认**：`python cli.py status` → schema 应显示 **v5**
2. **建区域**：白名单合规页 → 新建区域 → 目录填 `/sites/<你的站点>/Docs/Confidential`（或任意真实目录）→ 政策"仅指定人"、上限 write
3. **一键冻结**：展开区域 → "从当前权限导入" → 名单应出现当前所有组/个人（含其现有角色上限）→ 立即"核查" → 应零违规
4. **造一个越权**：在目录上手工给一个名单外人授权（或造一条指定人链接给名单外人）→ 再点"核查" → 应出现名单外授权/违规链接，仪表盘高危 KPI 同步 +1
5. **一键纠偏**：勾选违规 → 生成清除方案 → 先"仅预览"（零写入）→ 确认执行 → 审计日志可查 → 再核查应归零
6. **实时核查**：点"实时核查" → 秒级返回；若区域内有刚改的权限（未全量扫描），实时核查应比基线核查先发现
7. **任何人链接**：区域内造一条 Anyone 链接 → 核查应标红"严重 / 不可核验盲区"
8. **CLI 旁路**：`python cli.py zone list` / `python cli.py zone check --live` / `python cli.py zone report --json report.json`
9. **导出报告**：页面右上"导出报告"→ JSON 打开检查 zones/findings/summary 三段

## 已知边界（如实告知）

- 实时核查覆盖**库/文件级作用域**；站点级作用域回退基线数据（REST roleassignments 403 定论），页面会明确提示
- 实时核查的**组展开**用的是最近全量扫描的组成员快照（组员变动需全量扫描后更新）
- 区域只治理**区域内的例外权限**；站点级基线权限（如 Owners 全站控制）不在目录白名单管辖范围
- 权限超标项走人工（W6 角色切换未实证）；组授权撤销自动走 REST 路径（principal_id 可用时）
- 撤销链接后**原 URL 失效**（方案预览中有标注）

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 46 回复"` → `git push`）
首先目录路径怎么填？我这边方便得到https://danfoss.sharepoint.com/sites/BPHERDEEngineering/Shared%20Documents/General/01_Technology这种形式的地址

第二新建区域后，白名单成员的增上改查都没有

相关数据是否保存在数据库？

数据库保存了文件夹，成员信息，为什么不直接构成信息表保存在数据库，这样我直接浏览成员列表，选择某个成员加入或者移除某个白名单
