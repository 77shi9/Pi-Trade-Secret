# Round 31 — v14.1 平台更名 Danfoss 权限治理平台 + 新页面排查指引

## Pi 做了什么

1. 平台更名：标题栏 + 侧边栏品牌改为 **Danfoss 权限治理平台**
2. 重新构建前端（新功能确认已在产物中：文件访问查询 / 审计日志 / 站点切换器）

## 你那边看不到新页面的排查（按顺序）

**大概率是浏览器缓存了旧页面。** 按顺序执行：

```powershell
git pull
git log --oneline -1        # 应显示 v14.1 相关提交
python -m server            # 重启服务（Ctrl+C 停旧的再启动）
```

然后浏览器：**Ctrl + F5 强制刷新**（或 Ctrl+Shift+Delete 清缓存后重开）

**验证新功能是否到位**（三个标志）：
1. 侧边栏应有 **11 项**（原 9 项 + "文件访问查询" + "审计日志"）
2. 顶栏右侧应有 **站点下拉选择器**（全部站点 / BPHE RDE Engineering / TS）
3. 品牌区显示 **"Danfoss 权限治理平台"**

如果三项都有 → 前端正常，直接按 round_30 的清单体验新功能。
如果侧边栏还是 9 项 → 执行下面命令把结果发回来：
```powershell
git log --oneline -1
python -c "print(open('web/dist/index.html', encoding='utf-8').read()[:200])"
```

## 命名说明

你写的是 "Donfoss"，我按公司域名（danfoss.sharepoint.com）用了
**Danfoss**——如果确实需要拼写 Donfoss，说一声我改。

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 31 回复"` → `git push`）
侧边栏只有 原 9 项 没有 "文件访问查询" + "审计日志"

顶栏右侧没有 **站点下拉选择器**

品牌区显示 **"Danfoss 权限治理平台"**