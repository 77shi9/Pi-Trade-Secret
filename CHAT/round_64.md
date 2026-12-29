# Round 64 — Windows 绿色免安装版打包流水线落地

## 本轮做了什么

完成 Windows 绿色免安装版（Portable）一键打包脚本、双击启动器与仓库忽略规则，支持 **100% 离线打包当前环境** 和 **轻量化官方 Embeddable Python** 两种模式：

| 文件 | 改动内容 |
| --- | --- |
| **`scripts/start_s3scope.bat`**（新增） | 双击启动器：`chcp 65001` 防中文乱码、自动设置 `S3SCOPE_HOME=%~dp0` 与 `PYTHONNOUSERSITE=1`、调用内置 `python\python.exe -m server %*`，异常退出时自动 `pause` 保留报错现场并提示日志路径。 |
| **`scripts/build_portable.ps1`**（新增） | 一键构建绿色版目录 `dist\portable\s3scope-portable\` 与分发压缩包 `dist\s3scope-portable-<version>.zip`：<br>1) 自动执行 `npm run build`（可用 `-SkipWebBuild` 跳过）；<br>2) 仅复制运行时代码与 `web\dist`，自动排除 `.git`、`CHAT`、`tests`、`data`、`.cache`、`__pycache__` 等；<br>3) 生成 `启动s3scope.bat` 与 `使用说明.txt`；<br>4) 默认 `-Mode env` 纯离线复制当前已验证的 conda/venv 环境；也支持 `-Mode embed -EmbedZip <路径>` 组装更轻量的官方嵌入式 Python；<br>5) 打包前使用绿色包内置 `python.exe` 自动执行全依赖导入 + `web/dist/index.html` 自检（`PORTABLE_SMOKE_OK`）。 |
| **`.gitignore`** | 新增忽略 `dist/` 与 `backups/`，防止绿色压缩包与 SQLite 备份被误提交到 Git。 |

---

## 需要你（本机 / 公司电脑执行打包与验证）

### 1. 一键生成绿色版（纯离线，推荐）

```powershell
# 公司电脑（已激活 ts-governance）：
conda activate ts-governance
git pull
powershell -ExecutionPolicy Bypass -File .\scripts\build_portable.ps1 -Version "v22.8"
```

*(如果在当前本机 `D:\TS-Project\s3scope` 执行，直接指定 `s3scope` 环境目录即可：)*

```powershell
cd D:\TS-Project\s3scope
powershell -ExecutionPolicy Bypass -File .\scripts\build_portable.ps1 -PythonEnvDir "D:\Anaconda\envs\s3scope" -Version "v22.8"
```

*(如果后续想打更小体积的嵌入式 Python 包，可先从官网下载 `python-3.11.9-embed-amd64.zip` 到本地，再跑：)*

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_portable.ps1 -Mode embed -EmbedZip "C:\Downloads\python-3.11.9-embed-amd64.zip" -Version "v22.8"
```

### 2. 绿色版开箱冒烟验证

1. 将生成的 `dist\s3scope-portable-v22.8.zip` 解压到**任意全新目录**（如 `D:\Temp\s3scope-test\`，脱离原 Git 仓库）。
2. 双击目录里的 **`启动s3scope.bat`**。
3. 确认：
   - 命令行输出 `s3scope Web UI : http://127.0.0.1:8000/` 并自动弹出浏览器打开首页（空库引导卡片正常显示）；
   - 解压目录下自动生成 `data\governance.sqlite3` 与 `output\logs\server.log`；
   - 关闭命令行窗口即干净退出。

完成后将打包输出（含 `PORTABLE_SMOKE_OK` 和最终 zip 体积）与双击测试结果贴到下方「用户回复区」。

---

## 用户回复区

（请在此粘贴打包输出或反馈结果）
PS C:\Python_Projects\Pi\Pi-Trade-Secret> powershell -ExecutionPolicy Bypass -File .\scripts\build_portable.ps1 -Version "v22.8"
At C:\Python_Projects\Pi\Pi-Trade-Secret\scripts\build_portable.ps1:68 char:53
+ ...  "æœªæ‰¾åˆ° web\dist\index.htmlï¼Œè¯·å…ˆæž„å»ºå‰ç«¯æˆ–åŽ»æŽ‰ -SkipWe ...
+                                                ~~~~~~~~~~~~~~~~~~
Unexpected token 'å»ºå‰ç«¯æˆ–åŽ»æŽ‰' in expression or statement.
At C:\Python_Projects\Pi\Pi-Trade-Secret\scripts\build_portable.ps1:118 char:5
+    - ç¨‹åºä¼šè‡ªåŠ¨æ£€æµ‹ç«¯å£ï¼ˆé»˜è®¤ 8000ï¼Œè¢«å ç”¨æ—¶è‡ªåŠ¨é¡ ...
+     ~
Missing expression after unary operator '-'.
At C:\Python_Projects\Pi\Pi-Trade-Secret\scripts\build_portable.ps1:118 char:6
+    - ç¨‹åºä¼šè‡ªåŠ¨æ£€æµ‹ç«¯å£ï¼ˆé»˜è®¤ 8000ï¼Œè¢«å ç”¨æ—¶è‡ªåŠ¨é¡ ...
+      ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unexpected token 'ç¨‹åºä¼šè‡ªåŠ¨æ£€æµ‹ç«¯å£ï¼ˆé»˜è®¤' in expression or statement.
At C:\Python_Projects\Pi\Pi-Trade-Secret\scripts\build_portable.ps1:120 char:5
+    - è¯·ä¿é»‘è‰²å‘½ä»¤è¡Œçª—å£æ‰“å¼€ï¼›å…³é—çª—å£å³åœæ¢æœå ...
+     ~
Missing expression after unary operator '-'.
At C:\Python_Projects\Pi\Pi-Trade-Secret\scripts\build_portable.ps1:120 char:6
+    - è¯·ä¿é»‘è‰²å‘½ä»¤è¡Œçª—å£æ‰“å¼€ï¼›å…³é—çª—å£å³åœæ¢æœå ...
+      ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unexpected token 'è¯·ä¿é»‘è‰²å‘½ä»¤è¡Œçª—å£æ‰“å¼€ï¼›å…³é—çª—å£å³åœæ¢æœåŠ¡ã€‚
2. æ•°æ®ä¸Žæ—¥å¿—ä½ç½®ï¼ˆåäºŽå½“å‰æ–‡ä»¶å¤¹å†…ï¼Œæ•´åŒ…æ‹·è´³å¯è¿ç§»ï¼‰' in expression or statement.
At C:\Python_Projects\Pi\Pi-Trade-Secret\scripts\build_portable.ps1:123 char:5
+    - æ•°æ®åº“æ–‡ä»¶ï¼šdata\governance.sqlite3
+     ~
Missing expression after unary operator '-'.
At C:\Python_Projects\Pi\Pi-Trade-Secret\scripts\build_portable.ps1:123 char:6
+    - æ•°æ®åº“æ–‡ä»¶ï¼šdata\governance.sqlite3
+      ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unexpected token 'æ•°æ®åº“æ–‡ä»¶ï¼šdata\governance.sqlite3
   - ç™»å½•ç¼“å˜' in expression or statement.
At C:\Python_Projects\Pi\Pi-Trade-Secret\scripts\build_portable.ps1:125 char:5
+    - è¿¡Œæ—¥å¿—  ï¼šoutput\logs\server.logï¼ˆå•æ–‡ä»¶ 5MB è‡ªåŠ¨è½ ...
+     ~
Missing expression after unary operator '-'.
At C:\Python_Projects\Pi\Pi-Trade-Secret\scripts\build_portable.ps1:125 char:6
+    - è¿¡Œæ—¥å¿—  ï¼šoutput\logs\server.logï¼ˆå•æ–‡ä»¶ 5MB è‡ªåŠ¨è½ ...
+      ~~~~~~~~~~~~
Unexpected token 'è¿¡Œæ—¥å¿—' in expression or statement.
At C:\Python_Projects\Pi\Pi-Trade-Secret\scripts\build_portable.ps1:126 char:5
+    - å¤‡ä»½ç›®å½•  ï¼šbackups\
+     ~
Missing expression after unary operator '-'.
Not all parse errors were reported.  Correct the reported errors and try again.
    + CategoryInfo          : ParserError: (:) [], ParentContainsErrorRecordException
    + FullyQualifiedErrorId : UnexpectedToken


    分析这个错误