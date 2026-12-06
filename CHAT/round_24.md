# Round 24 — v12.3 第三轮架构审查（4 处修复）

## Pi 做了什么

第二轮前端审查 + 全项目架构复核，修复 4 处：

1. **接口纪律**：server 曾有对 remediate 私有函数 `_get_digest` 的死引用
   ——已移除（跨模块只用公共接口的规则现在完全成立）
2. **测试隔离**：ScanRegistry 从模块级全局变量移入 create_app 实例内
   （多实例/测试间不再共享扫描状态）
3. **死代码**：移除未使用的 `_scan_thread` 全局与 ThreadPoolExecutor 导入
4. **前端泄漏**：时间线页 resize 监听器用箭头函数且从不移除
   （每次切标签页泄漏一个）；改为具名函数 + onUnmounted 移除；
   组成员页补了刷新按钮

## 架构复核结论（依赖方向实测）

```
core ← store ← scan ← query ← remediate ← server ← web
```
严格单向、无循环、无私有引用——模块化/前后端分离/接口化三项全部达标。

## 希望得到什么

无必须任务。可快速回归验证：
```powershell
git pull
python -m server
```
切换各标签页几次再缩放窗口——图表应正常显示无报错；
组成员页右上角应有"刷新"按钮。

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 24 回复"` → `git push`）

