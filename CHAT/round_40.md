# Round 40 — v17.0 Path A 落地：Soybean 式外壳 + vue-router + 多标签页

## Pi 做了什么

**架构升级**（Element Plus 数据组件保留，未做 NaiveUI 全迁移——规避风险）：

1. **vue-router 路由表**：11 页注册为路由（meta: 标题/图标/固定标记）
2. **Soybean 式外壳** `layouts/AppShell.vue`：
   - 可折叠侧边栏（近黑 + 红竖条激活态）
   - 顶栏：面包屑 + 站点选择器 + 扫描状态
   - **多标签页栏**（标志特性）：访问过的页面变成标签，可关闭、
     可"关闭其他"，固定首页不可关
   - keep-alive 页面缓存（切换标签不丢状态）
3. **项目化结构**：`views/`（11 页面）+ `components/`（4 个复用组件）
   + `router/` + `composables/` + `layouts/` —— 标准企业前端目录
4. **URL 化导航**：跨页跳转改为真实 URL
   （`/member?email=x@x.com`、`/diff?b=快照id`）——可收藏、可分享
5. 按页面代码分割（每页独立 chunk）
6. vite 别名 `@` → src

79 个测试全过，构建通过。

## 希望得到什么（公司电脑）

```powershell
git pull
python -m server     # 重启 + Ctrl+F5
```

**重点体验**：
1. **多标签页栏**：访问几个页面 → 顶部出现标签；点 ✕ 关闭；"关闭其他"
2. **浏览器前进/后退**可用；**直接输入 URL**（如 /#/member?email=x）可达
3. **切换标签不丢状态**：查完 A 成员切走再切回，结果还在（keep-alive）
4. 侧边栏折叠按钮（左上角）

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 40 回复"` → `git push`）

