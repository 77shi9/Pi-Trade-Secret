# Round 47 — v20.1 白名单可用性修复（round 46 反馈逐项解决）

你反馈的 4 个问题全部处理完毕，其中一个是**真 Bug**，向你道歉——展开行没接事件导致名单编辑区看起来"不存在"。

## 逐项回应

### 1. 目录路径怎么填？ → 现在可以直接粘贴你手上的完整 URL

你给的这种地址**原样粘贴即可**：

```
https://danfoss.sharepoint.com/sites/BPHERDEEngineering/Shared%20Documents/General/01_Technology
```

系统自动做三件事：剥掉域名前缀（只取服务端相对路径）→ 解码 `%20` 为空格 → 去掉查询串/尾斜杠。前后端都做了归一化（双保险）。

另外新增了**目录搜索**：创建区域对话框里输入关键字（如 `General`、`01_Technology`、`Confidential`），从底账里的站点/文档库/文件夹**下拉直选**，不用手拈路径。

### 2. 新建区域后名单增删改查都没有 → 真 Bug，已修复 + 补了"选人"能力

- **根因**：`ensureEntries` 函数我定义了但忘了绑到表格的 `@expand-change` 事件上——展开区域行永远不会去拉名单，所以看起来什么都没有。v20.1 已接线。
- 顺手把你第 4 条建议也做了（见下）。
- 现在展开区域行：**搜索选择加入 / 在线改权限上限 / 移除 / 一键导入**，四项齐备。

### 3. 数据是否保存在数据库？ → 是

三张表都在 `data/governance.sqlite3`（Schema v5）：

| 表 | 内容 |
| --- | --- |
| `protected_zones` | 区域（站点、目录路径、链接政策、权限上限、启停） |
| `zone_allowlist` | 名单条目（主体、类型、每项权限上限、备注） |
| `compliance_findings` | 违规记录（类型/级别/状态，含基线与实时两种核查来源） |

### 4. 为什么不让用户浏览成员列表选人？ → 你说得对，已实现

新增 `/api/zones/{id}/candidates`：**直接从底账浏览选择**，不再手打邮箱——
- **组优先**：站点组列表（TS Owners 等）排前面，其次成员目录（含"几组/几条直接授权/几条链接"摘要）
- 自动排除已在名单里的主体和系统组（Limited Access/SharingLinks）
- 远程搜索（输入 yong / xu / Owners 即时过滤），也支持手输任意邮箱

## 其他修复

- 区域行新增**"底账未找到"警示标签**——路径拼错/未扫描时立即可见，不用等到核查才报错
- 名单每项可在线改**权限上限**（修了一个 FastAPI 坑：Pydantic 模型定义在 create_app 内部会被静默降级为 query 参数——必须模块级，已加测试锚点防回归）
- 测试 **109 个全过**（新增 6 个）；前端构建通过

## 希望得到什么（公司电脑）

```powershell
git pull
cd web; npm install; npm run build; cd ..
python -m server      # Ctrl+F5
```

### 验证清单（对应你的 4 条反馈）

1. **路径**：新建区域 → 直接粘贴 `https://danfoss.sharepoint.com/sites/BPHERDEEngineering/Shared%20Documents/General/01_Technology` → 保存 → 区域行应**无**"底账未找到"标签（01_Technology 若已在最近扫描范围内；若没有请先全量扫描一次）
2. **选目录**：新建区域对话框输入 `General` → 应出现底账里的候选目录下拉
3. **名单 CRUD**：展开区域行 → 搜索框输入成员姓名/组名 → 选择加入 → 在线改上限 → 移除——全流程应可用
4. **闭环**：加入名单 → 核查 → 造一个名单外授权 → 核查应检出 → 勾选 → 生成方案 → 确认执行 → 复查归零
5. **CLI 旁路**（同样支持 URL 直贴）：`python cli.py zone add --name "测试" --path "https://danfoss.sharepoint.com/sites/BPHERDEEngineering/Shared%20Documents/General/01_Technology"`

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 47 回复"` → `git push`）
![alt text](image.png)这是结果，实现新建保护区域，实现扫描，但是允许的白名单在哪里？具体白名单的成员，组没有相关界面和入口，也无法增删改查