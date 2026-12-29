# Round 65 — 修复 `build_portable.ps1` 在 Windows PowerShell 5.1 下的编码解析报错

## Round 64 报错根因分析

公司电脑运行的是 **Windows PowerShell 5.1**（`powershell.exe`）。PowerShell 5.1 读取**无 BOM 的 UTF-8 `.ps1` 文件**时会按系统 ANSI 代码页（中文 Windows 为 GBK / CP936）解析字节流；中文字符的 UTF-8 字节序列在 GBK 下被误解析为双引号或语法结束符，从而导致第 68 行、118 行附近出现大量 `ParserError: UnexpectedToken`（与代码逻辑无关）。

## 本轮修复

| 文件 | 修复内容 |
| --- | --- |
| **`scripts/build_portable.ps1`** | 全文改为 **100% 纯 ASCII 字符**（英文日志输出与注释，不含任何中文或全角标点），彻底根除 Windows PowerShell 5.1 / 7 及不同系统语言区域下的编码解析问题；同时将绿色包内启动器和说明文件名统一为纯 ASCII（`Start-s3scope.bat` 与 `README_PORTABLE.txt`），避免跨解压工具出现文件名乱码。 |
| **`scripts/PORTABLE_USAGE.txt`**（新增） | 将中文使用说明独立为 UTF-8 文本模板，打包时直接原样复制为 `README_PORTABLE.txt`，不再经过 PowerShell 语法解析器。 |

---

## 需要你（公司电脑重新执行打包与验证）

```powershell
conda activate ts-governance
git pull
powershell -ExecutionPolicy Bypass -File .\scripts\build_portable.ps1 -Version "v22.8"
```

打包完成后（确认输出 `PORTABLE_SMOKE_OK` 及 `[OK] Portable build complete!`）：
1. 将 `dist\s3scope-portable-v22.8.zip` 解压到任意全新目录（如 `C:\Temp\s3scope-test\`）。
2. 双击 **`Start-s3scope.bat`**，确认自动打开浏览器访问 `http://127.0.0.1:8000/` 且自动生成 `data\governance.sqlite3` 与 `output\logs\server.log`。
3. 将打包输出和双击测试结果贴到下方「用户回复区」。

---

## 用户回复区

（请在此粘贴打包输出或反馈结果）
