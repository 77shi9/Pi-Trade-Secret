# Round 28 — Round 27 验证结果分析 + v13.2 修改计划

## 总体汇报

40 项检查约 35 项 ✅，核心验证目标达成：**成员查询与 SharePoint 网页实地
核对一致**，整条链路（扫描→落库→查询→展示）数据正确。

| 页面 | 结果 | 备注 |
| --- | --- | --- |
| 1 仪表盘 | ✅ 8/9 | 阶段耗时图比例问题、时间显示 UTC |
| 2 成员目录 | ✅ 6/6 | 全部通过（含跳转修复） |
| 3 成员查询 | ✅ 7/7 | 人工比对一致 |
| 4 组成员 | ✅ 5/5 | 发现 BPHE 用 M365 组（见问题 A） |
| 5 变化对比 | ⚠️ 2/5 | 快照缺最近数据（设计如此，需补自动快照） |
| 6 时间线 | ❌ 空白 | Bug，需接口数据定位 |
| 7 历史记录 | 未填 | 待确认 |
| 8 治理操作台 | ✅ | 整体通过 |

---

## 问题原因分析

### Bug 1：时间线页面空白
`/api/timeline` 返回的 runs 数组中 `objects` 字段可能为 null
（stats_json 解析/字段问题），ECharts 画空线视觉空白。
**需要接口实际返回数据才能定论——见下方"需要你"第 1 条。**

### Bug 2：阶段耗时图 permission 不显示
v9.2 后权限走 $batch：permissions = 1.07 秒，枚举 = 839 秒。
同一线性轴上 1 秒柱子不到 1 像素 → 视觉消失。**比例问题，非数据缺失。**
修法：对数轴，或拆成两图（枚举 / 其他阶段）。

### 问题 3：时间显示 `2026-12-07T00:40:21+00:00`
数据库统一存 UTC（正确做法），前端直接显示原始字符串。
修法在前端：按浏览器本地时区格式化。

### 问题 4：变化对比只有 30 号前的快照
快照是独立动作（`snapshot create` 或 verify 自动生成），**扫描本身不生成
快照**——30 号后的多次扫描没人调 snapshot。你的建议正确，将补：
- 扫描完成后自动生成快照（标注 `auto: scan`）
- 快照重命名/备注（"清理张三前""年底审计"）
- 历史记录页每行"为此 run 建快照"按钮

### 问题 5：扫描记录保存 100 次还是最近几次？
`scan_runs` **永久保存全部**（审计需要）。只有**快照**有保留策略（26 个）。
20 万对象站点每次扫描约增 1~2 MB，一年约 100 MB，可接受。

---

## 回答你的治理问题

### 问题 A：zhangzhifeng 是 owner 却没有"所属组"？

**你在 4.2 看到的现象揭示了原因**：BPHE 的 Owners/Members 是 **M365 组
（Entra 组）**，不是 SharePoint 组。展开时看到的
`BPHERDEEngineering@danfoss.onmicrosoft.com` 和
`c:0o.c|federateddirectoryclaimprovider|...`（securitygroup）就是 M365 组
在 SharePoint 里的"占位符"——真正的成员列表在 Entra 里，REST 读不到。

| 站点 | 组类型 | 成员可读？ |
| --- | --- | --- |
| TradeSecret | 传统 SharePoint 组（Owners/TS-L1…） | ✅ 能 |
| BPHE | M365 组连接 | ❌ 只看到占位符 |

所以 zhangzhifeng 不是"没有组"，是**通过 M365 组间接获得 owner**，
只是我们目前看不见。这不是 bug，是两种站点架构的差异——但意味着
BPHE 的组数据不完整，**需要加 Entra 组成员展开**（P2）。

### 问题 B：几乎没有成员属于组，组管理没被应用——是错误吗？

**你的判断准确，这是本项目最有价值的治理洞察。**

现状：成员几乎全是直接授权（个人逐个授权）→ 人员变动时要逐个清理
（正是你做这个项目的根源）。组形同虚设。

**改进方向 = 从"个人直接授权"迁移到"组授权"**：
```
现在：用户 A → 直接授权文件1、文件2、文件3…（散落，难治理）
目标：用户 A → 加入"XX 组" → 组被授权文件夹（集中，清组即清权）
```

平台可支撑转型：成员目录已能标出"直接授权多"的人（迁移候选）→
plan 可扩展"建议加入组 X 替代直接授权"→ verify 验证权限等价。
这可作为后续的"组化建议"治理功能（P3）。

---

## v13.2 修改计划

| 优先级 | 内容 | 类型 |
| --- | --- | --- |
| P0 | 时间线空白（待数据定位） | Bug |
| P0 | 阶段耗时图改对数轴/拆图 | Bug |
| P1 | 全部时间按浏览器本地时区显示 | 体验 |
| P1 | 扫描完成自动快照 + 快照重命名 + 历史页建快照按钮 | 功能 |
| P2 | M365/Entra 组成员展开（BPHE 需要） | 新功能 |
| P3 | "组化建议"（识别直接授权密集用户，建议迁组） | 治理功能 |

---

## 需要你（公司电脑）

**1. 时间线接口返回数据（定位 Bug 1 的关键）**——server 运行中执行：
```powershell
python -c "import urllib.request,json; d=json.loads(urllib.request.urlopen('http://127.0.0.1:8000/api/timeline').read()); print('runs:', len(d['runs'])); print(json.dumps(d['runs'][:3], ensure_ascii=False, indent=2)); print('removals:', len(d['removals']))"
```

**2. 第 7 页历史记录**：是没时间验证，还是也有问题？若有问题简述现象。

**3. 确认优先级**：P0+P1 先做（v13.2），P2 单独版本（v13.3）——是否同意？
   或你想调整顺序。

把以上三点贴到回复区：
```powershell
git add CHAT
git commit -m "round 28 回复"
git push
```

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 28 回复"` → `git push`）

1.(base) PS C:\Windows\System32> python -c "import urllib.request,json; d=json.loads(urllib.request.urlopen('http://127.0.0.1:8000/api/timeline').read()); print('runs:', len(d['runs'])); print(json.dumps(d['runs'][:3], ensure_ascii=False, indent=2)); print('removals:', len(d['removals']))"
runs: 17
[
  {
    "run_id": "20261127T014900_c6e0fb",
    "started_at": "2026-11-27T01:49:00+00:00",
    "status": "partial",
    "objects": 119,
    "unique_scopes": 9,
    "inheritance_rate": 92.4
  },
  {
    "run_id": "20261127T021933_f657fb",
    "started_at": "2026-11-27T02:19:33+00:00",
    "status": "success",
    "objects": 119,
    "unique_scopes": 9,
    "inheritance_rate": 92.4
  },
  {
    "run_id": "20261127T045026_0e8630",
    "started_at": "2026-11-27T04:50:26+00:00",
    "status": "success",
    "objects": 119,
    "unique_scopes": 9,
    "inheritance_rate": 92.4
  }
]
removals: 0

2.第 7 页历史记录没有问题，显示良好

3.扫描完成自动快照，同时默认命名也转换时间 + 快照重命名，这个开发为一个模块功能，增加增删改查功能 + 历史页建快照按钮

4.P2 | M365/Entra 组成员展开（BPHE 需要） | 新功能 |
| P3 | "组化建议"（识别直接授权密集用户，建议迁组） | 治理功能 |  这两个先不管


5.改变布局，8大功能页面改为侧边选择，增加选择的质感设计，增加选项图标
