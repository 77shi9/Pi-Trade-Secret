# Round 55 — v21.5 UI 第二批 + 你的四项反馈全部落地

## 你提的四项

| # | 反馈 | 实现 |
| --- | --- | --- |
| 1 | 组成员页系统组名过长 | `SharingLinks.<guid>.<scope>.<guid>` 显示为 **`SharingLinks.cb3d4348-66a2`**（保留前两段）；悬停看完整名；**点击组名复制完整名称**。数据库始终保存完整名（视图/导出不受影响），只做显示层截断 |
| 2 | 执行第二批 | ✅ 全部落地（见下） |
| 3 | 仪表盘总耗时 `1070.1799999999998s` | 整数显示：`1070s`（图表数据保持原值，仅显示层取整） |
| 4 | 页面副标题隐藏式 | PageHeader 全局改造：悬停标题（带 ⓘ 标记）时浮出描述 tooltip，**12 个页面自动生效** |

**关于"系统组关联链接"**：组名里的 GUID 与 Graph 链接 ID 属于不同 ID 体系，无法按名称匹配。实现采用**关系匹配**——该系统组的角色指派落在哪个作用域，就把那个作用域上的共享链接作为"关联链接"显示（🔗 指定人/全组织/任何人链接 ↗）。匹配不到就不显示。已加后端测试。

**提醒**：你贴的截图是 v20.2 之前的旧构建（还有展开箭头和"说明"列）。请 `cd web; npm install; npm run build; cd ..` 后再验收，本轮改动较多。

## 第二批交付

| 任务 | 内容 |
| --- | --- |
| **例外权限树** | ① 节点两级信息：主行（图标+名称+独立权限/区域标签）+ 副行（👥 授权 ｜ 🔗 链接 ⚠️匿名 ｜ 覆盖 N 项继承，灰色小字）② **"仅看独立权限节点"开关**——纯继承容器收起，只剩断链点 ③ 搜索后**自动展开**匹配节点的祖先 + **蓝色高亮**匹配 ④ 详情面板新增**"复制完整路径"**按钮 ⑤ PermissionMatrix 标准化（浅表头/居中标记/行分隔线/hover——此前组件完全无样式，这是"矩阵可读性不足"的根因） |
| **白名单合规** | 违规行"详情"→ 右侧抽屉：检测结果/完整路径/授权主体/权限/触发规则（含明细键值）/治理状态/核查来源；主表保持瘦身 |
| **治理操作台** | 影响面措辞精确化："统计覆盖 N 项对象（含继承下游）"、组授权"影响组内 N 名成员"；方案对话框**执行前汇总**（勾选数/涉及资源/可自动/需人工/无效跳过 + 影响面口径说明）；确认执行后页面出现"上次执行：… **查看操作日志 →**"直接跳转 |

## 质量数据

- **132 个测试全过**（新增系统组关联链接匹配测试）
- pyflakes 全清；构建通过；浏览器冒烟 PASS 零报错

## 希望得到什么（公司电脑）

```powershell
git pull
cd web; npm install; npm run build; cd ..
python -m server      # Ctrl+F5（务必重启）
```

### 验收清单

1. **组成员页**：系统组显示 `SharingLinks.cb3d4348-66a2` 短名；悬停看全名；点击复制；类型筛选（常规/系统/空组）；有匹配的组显示"🔗 打开链接"
2. **例外权限树**：勾选"仅看独立权限节点"→ 纯继承容器收起；搜索 `General` → 自动展开 + 蓝色高亮；节点显示两级信息；点节点 → 右侧"复制完整路径"可用；权限矩阵有浅灰表头和 hover
3. **白名单合规**：点违规行"详情" → 抽屉显示触发规则与完整路径
4. **操作台**：选人 → 勾选 → 生成方案 → 预览对话框顶部有"执行前汇总"；确认执行后右侧出现"查看操作日志 →"
5. **仪表盘**：总耗时为整数（如 `1070s`）
6. **全部页面**：悬停页面大标题（带 ⓘ）显示描述

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 55 回复"` → `git push`）
命名空间：microsoft.graph

表示 OneNote 资源的入口点。

通过 Microsoft Graph API 对 OneNote 服务的所有调用都使用以下服务根 URL：

HTTP
https://graph.microsoft.com/{version}/{location}/onenote/ 
该位置可以是 Microsoft 365 上的用户笔记本，或是消费级 OneDrive、组笔记本或 Microsoft 365 上由 SharePoint 站点托管的团队笔记本。

用户笔记本要访问消费者版 OneDrive 或 OneDrive for Business 上的个人笔记本，请使用以下 URL 之一：

HTTP
https://graph.microsoft.com/{version}/me/onenote/{notebooks | sections | sectionGroups | pages} 
https://graph.microsoft.com/{version}/users/{userPrincipalName}/onenote/{notebooks | sections | sectionGroups | pages} 
https://graph.microsoft.com/{version}/users/{id}/onenote/{notebooks | sections | sectionGroups | pages} 
组笔记本要访问由某个组拥有的笔记本，请使用以下服务根 URL：

HTTP
https://graph.microsoft.com/{version}/groups/{id}/onenote/{notebooks | sections | sectionGroups | pages} 
SharePoint 站点笔记本要访问由 SharePoint 团队站点拥有的笔记本，请使用以下服务根 URL：

HTTP
https://graph.microsoft.com/{version}/sites/{id}/onenote/{notebooks | sections | sectionGroups | pages} 
授权

获取 Notebook 的 SharePoint 实际存储路径

---

## 补充（Pi）：OneNote 分享链接 → SharePoint 实际存储地址：API 分析与实现方案

### 一、先说结论

| 问题 | 结论 |
| --- | --- |
| 能否从分享网址**直接算出**存储地址？ | **不能**。链接里只有 OneNote 自己的标识，没有站点/路径信息 |
| 能否通过 **API** 查到？ | **可以，但不是一步到位**。没有"输入链接 → 返回路径"的单一接口，需要 2～3 次调用，且中间有一个需要实测的环节 |
| 能否做到"输入链接 → 直接给出存储地址"？ | **可以**。封装成一条命令/一个接口即可，但第一个真实样本到来前有 **1 个不确定点**（见第三节 N2） |

### 二、分享链接里到底有什么

部门公共 Notebook 的分享链接通常是这种形态：

```
https://tenant.sharepoint.com/sites/SiteName/NotebookName/_layouts/15/Doc.aspx?sourcedoc={GUID}&file=SectionName.one&action=edit&wd=target%28.one%7CGUID%2F%7C%7C%29
```

或者 OneNote 客户端/网页版复制出来的短链：

```
https://tenant.onenote.com/notebooks/xxxx/redir?resid=xxxx&authkey=xxxx
```

**关键点**：这类链接里有用的是 `sourcedoc={GUID}`（或 `resid=`）——它是 Notebook 在 SharePoint 里的 **DriveItem ID 或 List Item ID**。它**不包含**站点 URL、文档库名、服务器相对路径。所以无法从字符串本身推导出 `/sites/SiteName/Shared Documents/.../NotebookName` 这样的路径。

### 三、API 调用清单（按链接类型分两条路线）

#### 路线 A：`sourcedoc={GUID}` 形态（SharePoint 站点内 Notebook，你的场景）

链接里的 `{sourcedoc}` 是 **DriveItem ID**。Graph 有一个专门为这种场景设计的接口：

| 步骤 | 调用 | 作用 | 确定性 |
| --- | --- | --- | --- |
| A1 | `GET /v1.0/shares/u!{base64url}"{链接原文}""/driveItem` | **用分享链接直接换 DriveItem**（`$expand=driveItem` 也行）。Graph 的 shares 接口接受任意分享 URL，返回它指向的 item | ✅ 文档明确支持；需要 `Files.Read`（现有 `Sites.Read.All` 是否覆盖待实测） |
| A2 | `GET /v1.0/drives/{driveId}/items/{itemId}?$select=id,name,webUrl,parentReference,sharepointIds` | 从 item 拿 `sharepointIds`（`siteId` / `listId` / `listItemId` / `siteUrl`） | ✅ 与现有扫描器用的是同一组字段 |
| A3 | `GET /v1.0/sites/{siteId}/drives/{driveId}/root?$select=webUrl` | 文档库根的 `webUrl` → 推出**服务器相对路径前缀**（现有 `server_relative_path()` 已实现） | ✅ 项目已在用 |
| A4 | 拼接：`siteUrl` + 库相对路径（由 `parentReference.path` 去掉 `/drives/{id}/root:` 得到） | 得到 `/sites/SiteName/Shared Documents/General/NotebookName` | ✅ 纯字符串处理 |

**A1 是整个方案的关键**：Graph 官方文档《通过分享链接访问共享 DriveItem》明确支持 `GET /shares/{shareIdOrUrl}/driveItem`，其中 URL 需要转换成 **shareId 格式**（base64url 编码完整 URL 并加前缀 `u!`）。项目里 `core/http.py` 的白名单主机已包含 `graph.microsoft.com`，无需改客户端。

#### 路线 B：`onenote.com/.../redir?resid=` 形态（旧式 Notebook 链接）

| 步骤 | 调用 | 作用 | 确定性 |
| --- | --- | --- | --- |
| B1 | 同 A1（shares 接口对这类链接同样适用） | 换 DriveItem | 🟨 文档未明确覆盖此形态，**需实测**；失败则走 B2 |
| B2 | `GET /v1.0/sites/{siteId}/onenote/notebooks` → 遍历找 `links.oneNoteWebUrl` 或 `id` 与 resid 匹配的 | 用 OneNote API 反查 | ✅ 但需 `Notes.Read`，且需要先知道 siteId |

**建议只支持路线 A**（部门公共 Notebook 几乎都是这种），路线 B 给出明确提示"请从 OneNote 客户端复制链接"。

#### 不确定点（必须在真实租户上实测）

| 编号 | 不确定什么 | 怎么测 | 失败的退路 |
| --- | --- | --- | --- |
| **N1** | `shares/{url}/driveItem` 需要的权限范围。现有令牌是 `Sites.Read.All`；shares 接口文档要求 `Files.Read`（委派） | 用现有 TokenSession 调一次 A1，看是 200 还是 403 | 若 403：在 TokenSession 追加 `Files.Read` 作用域（**只读**，比当初被拒的 Files.ReadWrite 轻；你的租户是否允许用户级同意需试）。退退路：改用 A1' —— 直接 `GET /drives/{driveId}/items/{sourcedoc}`，其中 driveId 从本站已有的 `permission_scopes.graph_drive_id`（库里已存）取，逐库试 |
| **N2** | `sourcedoc` 的 GUID 到底是 **DriveItem ID** 还是 **List Item ID** | A1 成功则不用管；A1 失败时区分：DriveItem ID 是 `01ABCDEF...` 形态（字母数字混合），ListItem ID 是纯数字 | 如果是 ListItem ID：`GET /sites/{siteId}/lists/{listId}/items/{id}/driveItem` 转换（需先定位 listId——遍历本站库） |
| **N3** | Notebook 在 Graph 里是 **package**（一个文件夹型 item）还是单个文件 | A2 的返回里看 `package.type == "oneNote"` 与 `folder.childCount` | 两种都是合法 item，路径算法相同 |

**N1 是唯一真正影响可行性的点**，而它有一个不依赖新权限的退路（A1'），所以整体可行性判定为 **高**。

### 四、OneNote 相关 API 汇总（权限 vs 结构，分开看）

| 目的 | 接口 | 权限 | 本项目是否需要 |
| --- | --- | --- | --- |
| 分享链接 → item | `GET /shares/{shareId}/driveItem` | Files.Read（或退路 A1'） | ✅ 本需求核心 |
| item → 站点/库/路径 | `?$select=sharepointIds,parentReference,webUrl` | Sites.Read.All | ✅ 已有 |
| **谁能访问**（权限） | `GET /drives/{d}/items/{i}/permissions` | Sites.Read.All | ✅ **现有扫描器已在做** |
| Notebook → Section 列表 | `GET /sites/{s}/onenote/notebooks/{id}/sections` | **Notes.Read**（新增） | 🟨 可选，仅结构展示 |
| Section → 页面内容 | `GET /.../sections/{id}/pages` | Notes.Read | ❌ 与权限治理无关，不做 |

**注意分界线**：前三行是 **SharePoint/Drive 体系**（权限模型，现有令牌够用）；后两行是 **OneNote 体系**（内容结构，需要新同意）。"谁能访问这个 Notebook"属于前者，**不需要 Notes.Read**。

### 五、实现方案（输入链接 → 输出存储地址）

新增 `query/onenote.py`，公共接口一个：

```python
def resolve_note_link(client, share_url: str) -> dict:
    """OneNote 分享链接 → {site_url, site_id, drive_id, item_id, server_relative_path,
                          is_notebook, in_baseline, object_key, access_summary}
    A1 失败自动走 A1'（按库试 sourcedoc），两者都失败抛 ValueError 并给出可读原因。"""
```

调用链：`shares/u!{b64}/driveItem`（A1）→ 失败则遍历本站 `graph_drive_id` 逐库 `GET /drives/{d}/items/{sourcedoc}`（A1'）→ `parentReference` + 库 `webUrl` 拼服务器相对路径（A3/A4）→ **回查本地 SQLite**（`objects` 表按 path 匹配）→ 若已在底账，直接带出 `object_key` 并复用现有 `file_access()` 输出「谁能访问」。

对外暴露三处：

1. **CLI**：`python cli.py note resolve "<粘贴链接>"` —— 打印存储路径 + 是否在底账 + 谁能访问
2. **API**：`GET /api/note/resolve?url=...`（URL 需 urlencode）
3. **前端**：例外权限树页顶部加一个输入框「粘贴 OneNote 分享链接定位」，回车后树自动展开并高亮到该节点，右侧显示权限详情

**与现有项目共存**：纯新增模块，不改扫描器、不改 schema、不改任何权限计算——Notebook 对引擎来说就是一个"能被链接定位的 item"。工作量 **1 天**（含探针实测 N1/N2 + 测试）。

### 六、需要你提供 / 确认

1. **一个真实的分享链接**（脱敏后贴在下方即可，我需要看它的**形态**——是 `sourcedoc=` 还是 `onenote.com/redir?resid=`，以及 `action=` 后面的参数）
2. 确认这个 Notebook 在**公司电脑的 OneNote 客户端**里能正常打开（说明你的账号对它至少有读权限）
3. 同意我在公司电脑上跑一个**只读探针** `probes/note_link_probe.py`（净零操作，只做 GET），把结果 `results/note_link_probe.json` push 回来——探针会依次试 A1 和 A1'，一次性回答 N1/N2/N3

> 执行环境备注：本轮 Pi 的 bash 工具仍不可用（需重启 pi 才能加载 `shellPath`），因此本节为纯分析，探针脚本在下一轮 shell 恢复后提交。


https://danfoss.sharepoint.com/:o:/r/sites/HMS-HXModelisationSimulationTeam/SiteAssets/Haiyan%20R_D%20-%20Projects_?d=w249c84f125344e5ba5bd173164446fdc&csf=1&web=1&e=lAqEPy  这就是真实分享链接
---

## 补充 2：真实链接已提供——形态判定与公司电脑执行指令（Pi）

真实链接（形态分析）：

```
https://danfoss.sharepoint.com/:o:/r/sites/HMS-HXModelisationSimulationTeam/SiteAssets/Haiyan%20R_D%20-%20Projects_?d=w249c84f125344e5ba5bd173164446fdc&csf=1&web=1&e=lAqEPy
```

**形态判定：这是 SharePoint 原生分享链接（`/:o:/r/` 形态），不是 `sourcedoc=`/`resid=` 形态。**
好消息：这种链接**路径直接写在 URL 里**，无需 API 即可推导：

| 项目 | 值（从链接直接读出） |
| --- | --- |
| 站点 | `https://danfoss.sharepoint.com/sites/HMS-HXModelisationSimulationTeam` |
| 文档库 | `SiteAssets` |
| 对象名 | `Haiyan R_D - Projects_`（注意末尾下划线，是 Notebook 容器名的常见形态） |
| 服务器相对路径（推导） | `/sites/HMS-HXModelisationSimulationTeam/SiteAssets/Haiyan R_D - Projects_` |
| DriveItem GUID | `w249c84f125344e5ba5bd173164446fdc`（`d=` 参数，前缀 `w` 为 ShareLinks 变体） |

**推论**：这个 Notebook 在 **HMS-HXModelisationSimulationTeam** 站点的 **SiteAssets** 库——
不是 TradeSecret/BPHE，也不在任何个人 OneDrive。当前底账**未包含该站点**（还没扫过），
所以"谁能访问"需要先对该站点做一次扫描，或用反向查询接口在线查。

**探针已升级支持此形态**（probes/note_link_probe.py，本机已提交）：
parse 步骤会输出 sp_native 结构（站点/库/对象名/GUID/推导路径），
N1 仍会实测 shares 端点（回答权限问题），A2 会确认 package.type 是否 oneNote。

### 公司电脑执行指令（探针会弹浏览器登录 HMS 站点，只读）

```powershell
conda activate s3scope
git pull
python probes\note_link_probe.py --link "https://danfoss.sharepoint.com/:o:/r/sites/HMS-HXModelisationSimulationTeam/SiteAssets/Haiyan%20R_D%20-%20Projects_?d=w249c84f125344e5ba5bd173164446fdc&csf=1&web=1&e=lAqEPy" --site "https://danfoss.sharepoint.com/sites/HMS-HXModelisationSimulationTeam"
git add results && git commit -m "note link probe result" && git push
```

预期输出：parse_link（sp_native 四项）→ N1 shares 实测（回答权限问题）→
A2 item 详情（package.type 是否 oneNote）→ 服务器相对路径确认。

结果 JSON push 回来后我判读，然后实现 `query/onenote.py`（链接 → 存储地址 + 谁能访问）。
若要"谁能访问"，建议同时对 HMS 站点跑一次全量扫描（`python cli.py scan https://danfoss.sharepoint.com/sites/HMS-HXModelisationSimulationTeam`）——
多站点隔离架构直接支持，Notebook 就会进底账，白名单/操作台立刻可治理。
