# Round 56 — v21.6 新功能：链接解析（分享链接 → SharePoint 实际存储地址）

## 你要的功能已实现（独立页面 + 独立后端，其他功能零改动）

**输入**：一个 note 文件的分享链接
**输出**：SharePoint 实际存储地址（可点击打开 + 一键复制）

## 对你那条真实链接的解析结果

```
输入: https://danfoss.sharepoint.com/:o:/r/sites/HMS-HXModelisationSimulationTeam/
      SiteAssets/Haiyan%20R_D%20-%20Projects_?d=w249c84f...&csf=1&web=1&e=lAqEPy

输出:
  站点             HMS-HXModelisationSimulationTeam
  文档库           SiteAssets
  对象             Haiyan R_D - Projects_
  服务器相对路径   /sites/HMS-HXModelisationSimulationTeam/SiteAssets/Haiyan R_D - Projects_
  存储链接（可点） https://danfoss.sharepoint.com/sites/HMS-HXModelisationSimulationTeam/
                   SiteAssets/Haiyan%20R_D%20-%20Projects_
  DriveItem GUID   w249c84f125344e5ba5bd173164446fdc
```

## 关键设计决策（比原分析更简单）

你的真实链接是 **`/:o:/r/` 原生分享形态**——路径直接写在 URL 里。
因此本版**零 API 调用**：纯字符串解析，秒出结果，也不需要任何新权限同意。

- 支持：`:o:`（编辑）/ `:b:`（只读）等原生分享链接、有无 `/r/` 跳转、嵌套子文件夹、
  OneDrive `personal/` 形态、以及直接粘贴存储地址（自动规范化）
- 不支持：OneNote 客户端的 `sourcedoc/resid` 形态（路径不在 URL 里）——
  会返回明确的中文提示，教你如何从浏览器地址栏获取可用链接
- 权限仍由 SharePoint 校验：解析只给出地址，打开链接的人必须有访问权

## 新增文件

| 文件 | 内容 |
| --- | --- |
| `query/onenote.py` | 纯字符串解析器（4 种形态判定 + 3 类明确错误提示） |
| `POST /api/note/resolve` | API（模型在模块级——第二次防 Pydantic 嵌套坑） |
| `web/src/views/governance/NoteLink.vue` | 独立页"链接解析"（菜单 `ri/link-m`，路由 `/note-link`） |
| `tests/test_v21_onenote.py` | 9 个测试（含你的真实链接） |

## 质量数据

- **141 个测试全过**（新增 9 个：真实链接/只读嵌套/OneDrive 形态/直接地址/
  sourcedoc 拒绝/非 SharePoint/空输入/API 200/400）
- pyflakes 全清；构建通过；浏览器冒烟 PASS

## 希望得到什么（公司电脑）

```powershell
git pull
cd web; npm install; npm run build; cd ..
python -m server      # Ctrl+F5
```

### 验收清单

1. 侧边栏出现"链接解析"页（链子图标）
2. 粘贴你的 HMS OneNote 分享链接 → 解析 → 结果与上文一致
3. 点"打开存储位置 ↗" → SharePoint 网页应打开 SiteAssets 里该 Notebook 容器
   （能看到里面的 .one 分区文件）
4. 点"复制" → 剪贴板是干净的存储链接
5. 负路径验证：粘贴 OneNote 客户端的 sourcedoc 链接 → 应得到明确中文提示

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 56 回复"` → `git push`）
(base) PS C:\Python_Projects\Pi\Pi-Trade-Secret> python -m server                        
Traceback (most recent call last):
  File "<frozen runpy>", line 194, in _run_module_as_main
  File "<frozen runpy>", line 151, in _get_module_details
  File "<frozen runpy>", line 114, in _get_module_details
  File "C:\Python_Projects\Pi\Pi-Trade-Secret\server\__init__.py", line 13, in <module>
    from server.app import create_app
  File "C:\Python_Projects\Pi\Pi-Trade-Secret\server\app.py", line 11, in <module>
    from fastapi import FastAPI, HTTPException, Query
ModuleNotFoundError: No module named 'fastapi'
---

## 补充：启动报错 `No module named 'fastapi'` 的原因（Pi）

你贴的提示符是 `(base)`——fastapi 装在 **s3scope** conda 环境里，base 没有。
**先激活环境再启动**：

```powershell
conda activate s3scope
cd C:\Python_Projects\Pi\Pi-Trade-Secret
git pull
cd web; npm install; npm run build; cd ..
python -m server
```

如果提示 `conda activate s3scope` 找不到环境，用 `conda env list` 检查；
或在 PowerShell 里先 `conda init powershell` 重开终端。



页面功能没有问题，但是打开存储位置的链接指向的还是该note本身，不是SharePoint位置地址
https://danfoss.sharepoint.com/sites/HMS-HXModelisationSimulationTeam/SiteAssets/Haiyan%20R_D%20-%20Projects_

正确地址应该是  https://danfoss.sharepoint.com/sites/HMS-HXModelisationSimulationTeam/SiteAssets

修改这个错误