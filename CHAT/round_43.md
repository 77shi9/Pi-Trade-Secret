# Round 43 — v18.1 修复问题 1 + 2

## Pi 做了什么

1. **图标改 ri/ 前缀**（pure-admin 默认集合，观感更一致）——
   `ri/dashboard-line` `ri/user-3-line` 等，全部在 `@iconify/json/json/ri.json` 中验证存在
2. **删除仪表盘顶部重复提示行**——只保留扫描记录卡片头部那份

79 个测试全过。

## 希望得到什么（公司电脑）

```powershell
git pull
cd web && npm install && npm run build
python -m server     # ← 回到仓库根目录
# 浏览器 Ctrl+F5
```

验证：
1. 侧边栏图标应显示为 Remix 风格线性图标（不再是空白/问号）
2. 仪表盘顶部不再有重复提示行（只在扫描记录卡片头部一份）

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 43 回复"` → `git push`）

**问题 3（站点选择器 + 强制站点过滤）等待你确认后再做**——涉及 pure-admin 布局改造 + 后端接口强制校验，做完后站点切换才真正全局生效。
