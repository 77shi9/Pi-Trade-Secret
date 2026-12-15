# Round 51 — v21.2 🔴 操作台右侧权限清单不渲染：根因修复 + 浏览器冒烟加固

## 你的反馈完全属实，是我的 Bug

"点击成员 → 右侧完全不出现相关权限" —— 根因找到了：

**Console.vue 模板里我把变量名写错了**：右侧面板引用的是 `report.grants`，
但数据实际存在 `grantsReport` 里。于是点击成员后，模板抛出
`Cannot read properties of undefined (reading 'grants')`，右侧整块渲染失败——
你看到的就只剩左侧列表。

**为什么 129 个测试全过还是漏了**：后端测试不经过 Vue 模板。这类模板运行时
错误只有在真实浏览器里才炸——和上一轮 Pydantic-in-factory 是同一类教训的
前后端两面。已用无头浏览器冒烟测试堵死这个口子（见下）。

## v21.2 修复

1. 模板变量全部改为 `grantsReport.*`（6 处）
2. 成员徽标改用接口保证存在的 `group_count / direct_grant_count` 字段
3. **新增 `tools/console_smoke.py`**：Playwright 无头浏览器真流程冒烟——
   启动真实服务 + 内置模拟底账 → 成员列表 → 点人 → 权限清单渲染 →
   勾选 → 生成方案 → dry-run 预览，全程断言 + 收集浏览器报错。
   **实测 PASS，零浏览器报错**。以后每次前端改动都跑它，此类错误不再漏网

## 回答你的疑问：是否与其他功能保持独立？

**是，完全独立**：
- 操作台走 `remediate/selective.py` + `/api/principals/*/grants` + `/api/grants/remediate`，白名单合规走 `compliance/` 模块，互不依赖
- 唯一共用点：**M3 apply 执行器 + 审计日志**（这是刻意设计——写路径只有一条，安全模型统一）
- 联动效果：操作台清理完后，白名单页重新"核查"会同步反映（数据同源）

## 希望得到什么（公司电脑）

```powershell
git pull
cd web; npm install; npm run build; cd ..
python -m server      # Ctrl+F5（务必重启后端 + 强刷浏览器）
```

### 验证清单

1. **选人清理**：治理操作台 → 成员页签 → 点任一成员 → **右侧应立即出现**
   "权限清单 — xxx"：直接授权表（位置/角色/方式/影响面）+ 组成员身份 + 链接
2. **勾选**：勾一条"自动"授权 → 出现"已勾选 1 项" → 生成清理方案 →
   预览对话框（操作/方式/目标/影响面/手动链接）→ **仅预览** → 确认执行
3. **组**：组页签 → 点组 → 显示该组对各作用域的授权（含"覆盖 N 项"）→ 勾选 → dry-run
4. **移出组**：真实在组里的成员 → 勾选组成员身份 → 确认执行 → 站点权限页核对
5. **链接**：指定人链接收件人 → 勾选 → 方案显示"保留其余 N 人"
6. **独立性**：清理完去白名单页重新核查 → 结果应同步反映

（如你本机想跑同样的冒烟测试：`python tools/console_smoke.py`，需 playwright）

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 51 回复"` → `git push`）


功能基本实现，但是为什么yong.hu@danfoss.com有62个直接授权，因为管理员应该直接授予我一个文件夹权限，就是/sites/BPHERDEEngineering/Shared Documents/General  其他的子文件夹应该是直接继承的，为什么会全部出现？