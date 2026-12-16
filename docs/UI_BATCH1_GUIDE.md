# UI 第一批更改指导方案（交执行模型）

> 目标读者：执行本方案的 AI 模型。**严格按照本文件执行，不要自行扩大范围。**
> 基线：tag `v21.3`（commit `23746df`）。预计工期 2.5 天。
> 编写者已逐行核对当前代码，本文件中引用的文件名、行号、字段名均真实存在。

---

## 0. 执行前必读

### 0.1 环境（Windows PowerShell，每次都这样跑）

```powershell
conda activate s3scope                 # 必须；base 环境没有 fastapi
cd D:\TS-Project\s3scope               # 所有命令在仓库根目录执行
```

### 0.2 每完成一个任务（T1~T4），必须全部通过以下四关才能提交

```powershell
python -m unittest discover -s tests 2>&1 | Select-String "^(Ran|OK|FAILED)"   # 必须 129+ 全过
python -m pyflakes server/app.py store/schema.py remediate/ compliance/ query/ cli.py tests/   # 必须零输出
cd web; npm run build 2>&1 | Select-String "error|built in"; cd ..             # 必须 "built in"
cd ..; python tools/console_smoke.py 2>&1 | Select-String "PASS|ERROR|Error"   # 必须 "Console smoke PASS"
```

> 最后一条要在仓库根目录执行（`python tools/console_smoke.py`）。
> 任何一关失败 → **修好再继续**，不要跳过、不要注释掉测试。

### 0.3 硬性禁令（违反即返工）

| 禁止 | 原因 |
| --- | --- |
| 在 `create_app()` 函数内部定义 `class XxxBody(BaseModel)` | FastAPI 会把嵌套模型降级为 query 参数，返回 422。**本项目已踩坑两次**。所有 Pydantic 模型必须放在 `server/app.py` 模块顶层（与 `class ApplyBody` 同级） |
| 修改 `store/schema.py` 的 `SCHEMA_VERSION`、`TABLES`、`MIGRATIONS` | 本批次**不改数据库结构** |
| 修改 `remediate/apply.py`、`scan/`、`compliance/engine.py` 的业务逻辑 | 本批次只改展示与查询层 |
| 在 Vue 模板里引用 script 中不存在的变量 | v21.1 因此翻车过（`report.grants` vs `grantsReport`） |
| 更换主色/侧边栏配色、引入新图标库、引入新 npm 依赖 | 不在本批次范围 |
| 用 `git push --force`、`git reset --hard` | 用户在另一台电脑同步 |

### 0.4 关键事实澄清（建议文档中与真实代码不符之处，以本表为准）

| 建议文档的说法 | 真实情况 |
| --- | --- |
| 审计日志"时间与目标成员字段疑似错位" | **没有错位**。真问题是：操作列显示后端标识符、无分页筛选、只取最新 N 条 |
| "Success 状态使用红色" | **属实**，根因见 T1 |
| 存在"Full / Quick / Delta 三种扫描模式" | **不存在**。`scan_mode` 实际只有 `scope_full` / `verify` / `zone` 三种值 |
| 审计"仅显示最新 10 条" | 实际是 200 条（`limit=200`），但仍无分页 |
| `object_removals` 里有 `first_seen`/快照信息 | **没有**。表只有 6 列：`run_id, removed_at, object_key, object_type, path, name` |

---

## T1. 修复 StatusTag：扫描成功显示成红色（Bug）　⏱ 0.5 小时

### 问题根因（已确认）

`web/src/components/governance/StatusTag.vue` 第 13 行：

```js
success: 'full',       // 把"运行成功"映射到了 CSS 类 .tag.full
```

而 `.tag.full` 在 `web/src/views/governance/governance.css` 第 102 行定义为
**权限级别"Full Control"的红色**（`color: #991b1b; background: #fee2e2`）。
也就是把"权限级别色"和"运行状态色"两套语义混用了。

### 改动 1 — `governance.css`

在 `.tag.sys` 那一行**之后**、`.tag.unique` 之前，新增 4 个独立运行状态类
（**不要动现有的 `.tag.full/.edit/.read/.none`**，权限矩阵还在用它们）：

```css
.tag.run-success { color: #166534; background: #dcfce7; }
.tag.run-partial { color: #92400e; background: #fef3c7; }
.tag.run-failed  { color: #991b1b; background: #fee2e2; }
.tag.run-running { color: #1e40af; background: #dbeafe; }
```

### 改动 2 — `StatusTag.vue`

整文件替换为：

```vue
<template>
  <span class="tag" :class="cls" :title="hint">
    <span v-if="status === 'running'" class="dot running" />{{ label }}
  </span>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({ status: { type: String, default: '' } })

const MAP = {
  success: { cls: 'run-success', label: '成功',   hint: '扫描完整执行' },
  partial: { cls: 'run-partial', label: '部分完成', hint: '扫描执行但部分数据未采集到，统计值不完整' },
  failed:  { cls: 'run-failed',  label: '失败',   hint: '扫描未能完成' },
  running: { cls: 'run-running', label: '进行中', hint: '扫描正在执行' },
}
const cls = computed(() => (MAP[props.status] || { cls: 'none' }).cls)
const label = computed(() => (MAP[props.status] || { label: props.status }).label)
const hint = computed(() => (MAP[props.status] || { hint: '' }).hint)
</script>

<style scoped>
.tag { border: 1px solid transparent; }
.dot { display: inline-block; width: 6px; height: 6px; border-radius: 50%;
       margin-right: 6px; background: #2563eb; animation: blink 1.2s infinite; }
@keyframes blink { 50% { opacity: .25; } }
</style>
```

### 验收

- 历史记录页 + 仪表盘"扫描记录"表：成功 = **绿**"成功"，部分完成 = 橙，失败 = 红，进行中 = 蓝
- 成员权限查询页的权限矩阵（RoleTag / `.tag.full`）**仍是红色 Full Control**，未受影响

> **中文乱码注意**：保存 `.vue` 文件必须用 UTF-8（不带 BOM）。不要用系统默认的 GBK 编码写入。

---

## T2. 治理操作日志（原"审计日志"）　⏱ 1 天

### 现状

- 文件：`web/src/views/governance/Audit.vue`（共 59 行）
- 接口：`GET /api/audit`（`server/app.py` 第 877-889 行），只支持 `limit` 参数（≤500），无 offset、无筛选，返回 `{"entries": [...], "total": len(rows)}`（注意 `total` 是**本页条数**，不是总数）
- 前端一次取 200 条，全部塞进一个无分页的表

### 改动 1 — 后端 `/api/audit` 支持分页与筛选

把 `server/app.py` 中整个 `audit` 函数**替换**为：

```python
    @app.get("/api/audit")
    def audit(limit: int = Query(default=50, ge=1, le=200),
              offset: int = Query(default=0, ge=0),
              result: str | None = Query(default=None),
              action_type: str | None = Query(default=None),
              target: str | None = Query(default=None)) -> dict:
        """Governance operation log (paged + filterable).

        total = number of rows matching the filters (NOT the page size).
        """
        clauses: list[str] = []
        params: list = []
        if result:
            clauses.append("result = ?"); params.append(result)
        if action_type:
            clauses.append("action_type = ?"); params.append(action_type)
        if target:
            clauses.append("target_email LIKE ?"); params.append(f"%{target}%")
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        conn = open_db()
        try:
            total = conn.execute(
                f"SELECT COUNT(*) FROM audit_log {where}", params).fetchone()[0]
            rows = [dict(r) for r in conn.execute(
                "SELECT action_id, acted_at, operation_id, target_email, action_type, "
                "dry_run, result, object_path, principal_key, link_id, "
                "http_method, url, response_status, request_json, error "
                f"FROM audit_log {where} "
                "ORDER BY acted_at DESC, action_id DESC LIMIT ? OFFSET ?",
                params + [limit, offset]).fetchall()]
            action_types = sorted(r[0] for r in conn.execute(
                "SELECT DISTINCT action_type FROM audit_log ORDER BY action_type"))
            return {"entries": rows, "total": total, "limit": limit,
                    "offset": offset, "action_types": action_types}
        finally:
            conn.close()
```

### 改动 2 — 新建 `web/src/auditLabels.js`

后端标识符 → 中文。**必须覆盖下表全部 15 个值**（已从代码中 `grep "op": "` 核实）：

```js
/** Backend operation identifiers -> display labels (governance op log). */
export const ACTION_LABELS = {
  delete_role_assignment: '删除直接授权',
  remove_site_group_member: '移除组成员',
  revoke_sharing_link: '撤销共享链接',
  update_sharing_link_recipients: '更新链接收件人',
  skip_system_group: '跳过系统组',
  skip_m365_group_manual: '跳过 M365 组（人工）',
  review_extra_principal: '人工核实：名单外授权',
  review_grant: '人工核实：授权',
  review_group_member: '人工核实：组成员',
  review_link: '人工核实：链接',
  review_link_owner: '人工核实：链接创建者',
  review_role_change: '人工处理：权限级别调整',
  review_sharing_link: '人工核实：共享链接',
}
export const actionLabel = (t) => ACTION_LABELS[t] || t || '—'

export const RESULT_LABELS = {
  ok: '成功', failed: '失败',
  skipped_manual: '跳过（需人工）', skipped_protected: '跳过（受保护）',
}
export const resultLabel = (r) => RESULT_LABELS[r] || r || '—'
```

### 改动 3 — 新建 `web/src/views/governance/Audit.vue`（整文件替换）

要求：
- 使用 `PageHeader` 组件，标题 **"治理操作日志"**，副标题："清除操作的全量留痕：谁在何时对什么执行了什么、结果如何"
- 顶部筛选栏：`el-select` 结果（全部/成功/失败/跳过（需人工）/跳过（受保护））、`el-select` 操作类型（选项来自接口返回的 `action_types`，用 `actionLabel` 显示中文）、`el-input` 目标成员关键字（回车触发）
- 表格列：时间 ｜ 目标 ｜ 操作（中文）｜ 对象（用 `<PathText :path="row.object_path" />`）｜ 方式 ｜ 结果（中文标签）｜ 详情（展开行）
- 方式列逻辑：`row.dry_run === 1` 显示灰色标签"预览"；否则显示 `row.http_method || '—'`
- 结果标签颜色：成功=success，失败=danger，跳过*=info
- 展开行显示：operation_id、URL、HTTP 状态码、请求体（`row.request_json`）、错误信息（红色）
- 底部 `el-pagination`，`layout="total, prev, pager, next"`，`:page-size="50"`，`:total="total"`，切换页码时以 `offset = (page-1)*50` 重新请求
- 所有时间用 `fmt(row.acted_at, true)`
- 沿用现有写法：`import { api, fmt } from '@/api/governance'`、`PathText`、`onSiteChanged(() => load())`
- `load()` 请求示例：`/api/audit?limit=50&offset=0&result=failed`

参考骨架（可以补充样式，但字段名不要改）：

```vue
<template>
  <div class="page">
    <PageHeader title="治理操作日志"
                subtitle="清除操作的全量留痕：谁在何时对什么执行了什么、结果如何" />
    <el-card shadow="never">
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:12px">
        <el-select v-model="filters.result" clearable placeholder="结果" style="width:160px"
                   @change="reload">
          <el-option v-for="(label, key) in RESULT_LABELS" :key="key" :label="label" :value="key" />
        </el-select>
        <el-select v-model="filters.action_type" clearable filterable placeholder="操作类型"
                   style="width:220px" @change="reload">
          <el-option v-for="t in actionTypes" :key="t" :label="actionLabel(t)" :value="t" />
        </el-select>
        <el-input v-model="filters.target" clearable placeholder="目标成员关键字"
                  style="width:220px" @keyup.enter="reload" @clear="reload" />
        <el-button :loading="loading" @click="reload">刷新</el-button>
        <span class="dim">共 {{ total }} 条</span>
      </div>
      <!-- 表格 + 展开行 + 分页，按上文要求实现 -->
    </el-card>
  </div>
</template>
```

### 改动 4 — 菜单更名

`web/src/router/modules/home.ts` 中：

```ts
meta: { title: "审计日志", icon: "ri/book-2-line", showLink: true }
```

改为 `title: "治理操作日志"`。**路由 path `/audit`、name `Audit`、icon 都不要改。**

### 改动 5 — 测试（替换 `tests/test_v14.py` 中的 `AuditEndpointTest` 类）

`tests/test_v14.py` 第 162 行起的 `AuditEndpointTest` 类**没有 `setUpClass`**，`c` 是 `test_audit` 方法里的局部变量。
因此不要新增方法，而是**把整个类替换**为下面的内容（原有断言全部保留，只是把初始化提到类级别）：

```python
class AuditEndpointTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        db = str(Path(tmp.name) / "governance.sqlite3")
        run_scan("https://danfoss.sharepoint.com/sites/TS", db, client=FakeClient())
        cls.c = TestClient(create_app(
            db, "https://danfoss.sharepoint.com/sites/TS",
            scan_client=FakeClient(), apply_client=FakeApplyClient()))
        plan = cls.c.post("/api/plans", json={"email": "writer@danfoss.com"}).json()
        cls.c.post("/api/apply", json={"plan": plan, "confirm": True})

    def test_audit(self):
        r = self.c.get("/api/audit")
        self.assertEqual(r.status_code, 200)
        entries = r.json()["entries"]
        self.assertGreaterEqual(len(entries), 1)
        self.assertEqual(entries[0]["action_type"], "delete_role_assignment")
        self.assertEqual(entries[0]["result"], "ok")

    def test_audit_paged_and_filtered(self):
        r = self.c.get("/api/audit", params={"limit": 1, "offset": 0})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(len(body["entries"]), 1)
        self.assertGreaterEqual(body["total"], 1)
        self.assertIn("delete_role_assignment", body["action_types"])
        # total is the filtered grand total, not the page size
        r = self.c.get("/api/audit", params={"limit": 1, "offset": 0, "result": "ok"})
        self.assertGreaterEqual(r.json()["total"], 1)
        self.assertEqual(len(r.json()["entries"]), 1)
        r = self.c.get("/api/audit", params={"result": "failed"})
        self.assertEqual(r.json()["total"], 0)
        r = self.c.get("/api/audit", params={"target": "writer"})
        self.assertGreaterEqual(r.json()["total"], 1)
        r = self.c.get("/api/audit", params={"target": "nobody-zzz"})
        self.assertEqual(r.json()["total"], 0)
        r = self.c.get("/api/audit", params={"limit": 0})
        self.assertEqual(r.status_code, 422)
```

替换前先确认文件顶部的 import 已包含 `tempfile`、`Path`、`TestClient`、`create_app`、`run_scan`、`FakeClient`、`FakeApplyClient`（现有代码已在用，应该都在；缺哪个补哪个）。

### 验收

- 侧边栏显示"治理操作日志"
- 操作列全是中文；筛选"失败"时显示 0 条；翻到第 2 页数据不重复
- 现有 `test_audit`（断言 `action_type == "delete_role_assignment"`）仍然通过——**后端返回的 `action_type` 字段保持原始值，不要在后端翻译**

---

## T3. 时间线：区分扫描完整性 + "扫描差异记录"　⏱ 1 天

### 现状

- `/api/timeline`（`server/app.py` 第 559 行起）返回 `runs`（已含 `status`）和 `removals`
- `Timeline.vue` 的 `render()` 把所有 `objects != null` 的运行都画进折线，**忽略 status** → partial 扫描会让折线暴跌，造成"权限大幅波动"的假象
- `removals` 只有 `removed_at, object_type, path, name` 四个字段，**无法显示"首次发现缺失时间/最近出现快照"**，不要尝试实现这两列

### 改动 1 — `Timeline.vue` 模板

1. 副标题改为："站点内容变更趋势与扫描差异记录。仅完整扫描计入趋势线。"
2. 第一张卡片标题改为 `📈 底账走势（仅完整扫描）`，卡片内图表上方加一行图例说明：
   - `● 实整线` = 完整扫描（success）　`◌ 虚线点` = 非完整扫描（partial/failed），不连入趋势
3. 第二张卡片标题 `🗑 对象消失记录` 改为 `🔍 扫描差异记录`，并在标题下方加一个 `el-alert`（type="info"，`:closable="false"`）：
   > 某次扫描未再次发现的对象会记录在此。它**可能**已从 SharePoint 删除，也可能是扫描未采集到（如部分完成）、或对象被移动/重命名。本记录不等同于"已确认删除"。
4. 表格新增一列 **"来源扫描"**（放最后，`min-width="200"`，用 `<span class="mono">{{ row.run_id }}</span>`），空值显示 `—`
5. 类型列：把 `📁`/`📄` emoji 换成纯文字"文件夹"/"文件"（保留 `.type-pill` 样式）；空状态的 `📭` 换成文字"暂无记录"
6. PageHeader subtitle 中不要再出现"对象消失记录"

### 改动 2 — `Timeline.vue` 的 `render()`

整函数替换为：

```js
function render(runs) {
  if (!chart.value) return
  instance = instance || echarts.init(chart.value)
  const fmtTime = (r) => fmt(r.started_at)
  // 完整扫描：实线趋势；非完整扫描：孤立散点，不连入折线
  const complete = runs.filter(r => r.objects != null && r.status === 'success')
  const incomplete = runs.filter(r => r.objects != null && r.status !== 'success')
  if (!complete.length && !incomplete.length) return
  const xAll = runs.filter(r => r.objects != null).map(fmtTime)
  const point = (r, v) => (v == null ? null : { value: [fmtTime(r), v] })
  instance.setOption({
    color: ['#1e3a5f', '#00bfa5'],
    tooltip: { trigger: 'axis' },
    legend: { data: ['对象总数', '独立作用域', '非完整扫描'], top: 8, textStyle: { fontSize: 13 } },
    grid: { left: 70, right: 50, top: 50, bottom: 40 },
    xAxis: { type: 'category', data: xAll, axisLabel: { fontSize: 12, color: '#6b7280' } },
    yAxis: [
      { type: 'value', name: '对象数', axisLabel: { fontSize: 12 } },
      { type: 'value', name: '作用域', axisLabel: { fontSize: 12 }, splitLine: { show: false } },
    ],
    series: [
      { name: '对象总数', type: 'line', smooth: true, showSymbol: true, connectNulls: true,
        data: complete.map(r => point(r, r.objects)),
        lineStyle: { width: 2.5 }, areaStyle: { opacity: .06 } },
      { name: '独立作用域', type: 'line', yAxisIndex: 1, connectNulls: true,
        data: complete.map(r => point(r, r.unique_scopes)),
        lineStyle: { width: 2, type: 'dashed' } },
      { name: '非完整扫描', type: 'scatter', symbolSize: 9, itemStyle: { color: '#f59e0b' },
        data: incomplete.map(r => point(r, r.objects)) },
    ],
  }, true)
}
```

> 注意 `setOption(option, true)` 的第二个参数 `true` 表示不与旧 option 合并，切换站点时不会残留上一个站点的数据。

### 改动 3 — 后端 `/api/timeline` 的 `removals` 增加 `run_id`

`server/app.py` 中这一行：

```python
"SELECT removed_at, object_type, path, name FROM object_removals "
```

改为：

```python
"SELECT removed_at, run_id, object_type, path, name FROM object_removals "
```

（**只加一个字段，不改表结构。**）

### 改动 4 — 测试

在 `tests/test_v21_tree_views.py` 的 `TreeTest` 类末尾追加：

```python
    def test_timeline_api_carries_status_and_run_id(self):
        from fastapi.testclient import TestClient
        from server.app import create_app
        client = TestClient(create_app(self.db_path, "https://danfoss.sharepoint.com/sites/TS"))
        data = client.get("/api/timeline").json()
        self.assertGreaterEqual(len(data["runs"]), 1)
        self.assertIn("status", data["runs"][0])
        self.assertIsInstance(data["removals"], list)
        # every removal row exposes run_id for the "来源扫描" column
        for row in data["removals"]:
            self.assertIn("run_id", row)
```

### 验收

- 悬停折线图：success 的点是实线；如果历史上有 partial 扫描，会以**橙色孤立散点**出现，不拉低折线
- 第二张卡片标题是"扫描差异记录"，上方有免责说明
- 页面上不再出现"对象消失"字样

---

## T4. 白名单合规：分离"检测结果"与"治理状态"　⏱ 0.5 天

### 概念（先理解再改）

- **检测结果**（是否违反规则）：由 `severity` + `finding_type` 表达 → 严重/高危/中危 + 名单外授权/权限超标/违规链接/不可核验盲区。**只要授权还在，这一列永远不变。**
- **治理状态**（人是否处理过）：由 `status` 字段表达。`open`=未处理，`acknowledged`=已确认（**知道了，但没清理**），`dismissed`=已忽略，`resolved`=已解决。
- 核心要讲清楚的一句话：**"已确认" ≠ "已清理"**。

### 改动 1 — `Compliance.vue` 违规表

1. 把现有的 `label="状态"` 列（当前第 248 行附近）替换为 **"治理状态"** 列，宽 `width="110"`：

```vue
        <el-table-column label="治理状态" width="110">
          <template #default="{row}">
            <el-tag size="small" :type="govTagType(row.status)">
              {{ GOV_STATUS[row.status]?.label || row.status }}
            </el-tag>
          </template>
        </el-table-column>
```

2. "级别"列的表头改为 `label="检测结果"`（宽 `width="100"`）。标签内容不变。
3. "说明"列（当前 `min-width="240"` 的那列）**整列删除**——说明文字很长，是表格拥挤的主因。把说明挪到"主体 / 链接"列的悬停提示里：给"主体 / 链接"列的 `<template #default>` 最外层包一个 `<span :title="detailText(row)">…</span>`。
4. 状态筛选下拉（`statusFilter`）的选项文案改为：
   - `open` → `未处理`
   - `acknowledged` → `已确认（未清理）`
   - `dismissed` → `已忽略`
   - `""` → `全部`
5. 在违规清单卡片的标题右侧、筛选栏左边，加一个提示（`el-tooltip` 包一个文字 `ⓘ 已确认 ≠ 已清理`），tooltip 内容：
   > 治理状态只记录人工处理进度。"已确认"表示已知晓该违规，但授权仍然存在，直到通过清除方案真正移除后再次核查，该项才会消失。

### 改动 2 — `<script setup>` 新增常量与函数

放在 `const TYPES = {...}` 之后：

```js
const GOV_STATUS = {
  open:         { label: '未处理',        hint: '尚未处理' },
  acknowledged: { label: '已确认',        hint: '已知晓，但授权仍存在，尚未清理' },
  dismissed:    { label: '已忽略',        hint: '人工判定无需处理' },
  resolved:     { label: '已解决',        hint: '已通过清除方案移除' },
}
const govTagType = (s) => ({ open: 'warning', acknowledged: 'primary',
                             dismissed: 'info', resolved: 'success' }[s] || 'info')
```

### 禁止事项（T4）

- **不要改后端** `compliance/engine.py` 的 status 取值与流转逻辑
- **不要改"标记已确认 / 忽略 / 恢复开放"三个按钮的行为**，只改筛选下拉的文案
- 不要删除"核查"列（基线/实时）

### 验收

- 表头显示"检测结果"和"治理状态"两列，没有"说明"列，表格明显变窄
- 把一条违规"标记已确认" → 筛选"已确认（未清理）"能查到它；它**仍然出现在"全部"里**
- 鼠标悬停主体列，能看到原来的说明文字
- `tools/console_smoke.py` 仍 PASS

---

## 5. 完成后的交付步骤

1. 跑完 0.2 节四关，全部通过
2. 更新 `RELEASE_LOG.txt`：在文件顶部标题分隔线之后、`██ v21.3` 之前，插入新条目 `██ v21.4 | <今天日期> | UI 第一批：运行状态色修复 / 治理操作日志 / 时间线完整性 / 治理状态分离 ██`，用与现有条目相同的格式简述 T1~T4
3. 新建 `CHAT/round_54.md`，包含：改动摘要（T1~T4 各一小段）、验证命令、需要用户在公司电脑确认的验收清单（照抄各任务的"验收"小节）
4. 提交并打标签：

```powershell
git add -A
git commit -m "v21.4: UI batch 1 — StatusTag run-state colors, governance op log (paged/filtered/Chinese labels), timeline scan-completeness, compliance detection-vs-remediation status"
git tag v21.4
git push origin main v21.4
```

如果 `push` 被拒绝（远端有用户的新提交）：执行 `git pull --rebase`，**重新跑一遍四关**，再 push。不要用 force。

---

## 6. 自检清单（提交前逐条打勾）

- [ ] 历史记录页"成功"是绿色
- [ ] 权限矩阵里 Full Control 仍是红色
- [ ] 侧边栏显示"治理操作日志"，路由仍是 `/audit`
- [ ] `/api/audit` 返回的 `total` 是筛选后的总数，不是本页条数
- [ ] 所有 Pydantic 模型都在 `server/app.py` 模块顶层
- [ ] `SCHEMA_VERSION` 仍是 5，`git diff store/schema.py` 为空
- [ ] `git diff remediate/ scan/ compliance/engine.py` 为空
- [ ] 时间线页没有"对象消失"字样
- [ ] 白名单页有"检测结果"和"治理状态"两列
- [ ] 新增的 `.vue` / `.js` 文件为 UTF-8 编码，页面上中文正常
- [ ] 测试数 ≥ 131（129 + T2 的 1 个 + T3 的 1 个）
- [ ] `web/dist` 已重新构建（`npm run build`）
