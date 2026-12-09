# Round 45 — v19.0 前端全面重设计（round_44 七条建议落地）

## Pi 做了什么

### 核心修复
1. **快照对比功能恢复**——`$emit('diff-with')` 在 pure-admin 架构下没有
   接收方（旧版 AppShell 接收），改为 `router.push` 直接跳转
2. **表格 `fixed="right"` 列不可见**——Element Plus 的 fixed 列与
   pure-admin 嵌套布局冲突，Snapshots / FileMatrix 两处移除

### 七条建议逐项落地

| round_44 建议 | 落地 |
| --- | --- |
| 问题一：视觉层级失控 | 每页顶部加 **KPI 概览卡**（先看状态→再操作→最后表格） |
| 问题二：留白糟糕 | 创建区改**固定宽卡片布局**（左侧 320px + 右侧列表）|
| 问题三：颜色不存在 | 全新设计系统：品牌深蓝+青绿+风险橙+危险红，语义化标签 |
| 问题四：表格密度太大 | 历史记录页加 4 张 KPI 统计卡 |
| 问题五：时间线极丑 | 标题层级化 + 类型 pill + mono 路径 + 空态组件 |
| 问题六：缺少 Dashboard 思维 | 仪表盘 6 张 KPI 卡（对象/例外/继承率/链接/组/数据库）|
| 问题七：品牌感为零 | governance.css 全套设计令牌（主色/字号/间距/阴影） |

### 字号调大
基础字号从 14px → **15px**（+7%），表格 13px，数字 32px tabular-nums

79 个后端测试全过，Playwright 验证 4 页 + 快照对比跳转 → Diff 页 ✓。

## 希望得到什么（公司电脑）

```powershell
git pull
cd web; npm install; npm run build; cd ..
python -m server     # 根目录 + Ctrl+F5
```

**重点体验**：
1. 仪表盘：6 张 KPI 卡 + 环形图中心显示总秒数 + 青绿色 TOP5
2. 快照管理：顶部 4 张 KPI + 左侧创建卡片 + 点"对比"应跳到变化对比页
3. 历史记录：顶部 4 张统计卡（成功率/平均耗时）
4. 时间线：更清晰的标题层级和消失记录表

截图对比新旧效果，继续逐页打磨。

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 45 回复"` → `git push`）

