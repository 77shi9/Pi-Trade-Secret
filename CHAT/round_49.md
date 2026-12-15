# Round 49 — v21.0 例外权限树 + 清晰数据库视图（你确认的方案落地）

## 按你的三项决定执行

| 你的决定 | 落地 |
| --- | --- |
| 问题 2 采用**例外权限树** | ✅ "文件访问查询"页整体重写为"例外权限树" |
| 问题 1（组成员 17→2）**先不处理** | ⏸ 已拖置；建议后续跑只读诊断探针定位根因 |
| 问题 4 采用**零风险视图** | ✅ 5 个视图已固化进数据库，DB Browser 直接浏览 |
| 问题 3（勾选清理）| ⏭ 下一轮（按计划表 D4–D5） |

## 一、例外权限树（菜单名已改为"例外权限树"）

**设计**：资源管理器式目录结构，但只高亮治理关心的东西——

```
🌐 TS（独立权限 · 👥1 · 🔗1）
└── 📚 Docs（独立权限 · 👥1 · 覆盖 2 项继承）
    └── 📁 sub（独立权限 · 👥1 · 🔗1 · 覆盖 1 项继承 · 🛡️ Tech）
```

- **全部容器**（站点/库/文件夹，几百个节点）都展示；**继承的 20 万文件不渲染**，
  折算成最近独立祖先的"覆盖 N 项继承"徽标
- **独立权限节点**带红色标签 + 三个徽标：👥授权数（已排除系统主体）、
  🔗链接数（匿名链接单独 ⚠️ 标出）、🛡️所属白名单区域（与你的 Tech 区域联动）
- **点击任意节点** → 右侧面板显示该作用域的授权人/组（Full Control/Contribute/Read
  矩阵）+ 链接表（任何人链接标红）
- 关键字过滤：输入 `General` / `01_Technology` 即时过滤树
- 虚拟滚动（el-tree-v2），200k 站点无压力

**实现注**：发现并修复了库节点 parent_path 为空的挂树问题（路径前缀回退匹配）。

## 二、清晰数据库（视图方案）

5 个视图已**固化在 data/governance.sqlite3 里**，用 DB Browser for SQLite 打开即可看到，
全部自动按"每站点最新扫描"过滤，**不需要懂 run_id**：

| 视图 | 内容 |
| --- | --- |
| `v_members` | 成员清单（每站点每人：所在组、直接授权数） |
| `v_granted_folders` | 单独授权的文件/文件夹（授权人数/链接数/覆盖对象数/**所属白名单区域**） |
| `v_grant_details` | 授权明细（路径 × 主体 × 角色 × permission_id） |
| `v_groups` | 站点组清单（含成员数） |
| `v_latest_runs` | 各站点最新扫描（内部基础视图） |

CLI：
```powershell
python cli.py db views                                  # 视图清单 + 行数
python cli.py db export --view v_members                # 导出 CSV（Excel 直接打开）
python cli.py db export --view v_granted_folders --csv folders.csv
```

## 测试与质量

- **119 个测试全过**（新增 10 个：树结构/徽标/区域联动/视图内容/CSV 导出/API/CLI）
- pyflakes 全清；前端构建通过

## 希望得到什么（公司电脑）

```powershell
git pull
cd web; npm install; npm run build; cd ..
python -m server      # Ctrl+F5
python cli.py db views
```

### 验证清单

1. **例外权限树**：侧边栏"例外权限树"页 → 应看到 BPHE 的目录结构；
   独立权限节点带红标签 + 👥/🔗 徽标；你的 Tech 区域节点带 🛡️ Tech 盾牌；
   General 等大文件夹显示"覆盖 N 项继承"
2. **点击节点**：右侧应出现该作用域的授权矩阵和链接表；继承节点显示"继承自上级作用域"
3. **过滤**：输入 `01_Technology` → 树即时过滤
4. **视图**：`python cli.py db views` → 5 个视图有行数；
   `python cli.py db export --view v_granted_folders` → 用 Excel 打开 data/v_granted_folders.csv，
   检查"单独授权对象"清单是否符合你对着站点权限页看到的例外
5. **DB Browser**：打开 data/governance.sqlite3 → 应能看到 5 个视图直接浏览

## 下一轮预告

- 问题 3：治理操作台"选人 → 权限清单 → 勾选清理"（计划表 D4–D5）
- 问题 1：组成员诊断探针（等你确认时机）

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 49 回复"` → `git push`）


 解决问题 3：治理操作台"选人 → 权限清单 → 勾选清理"（计划表 D4–D5）