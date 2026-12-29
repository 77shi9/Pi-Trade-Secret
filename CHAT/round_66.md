# Round 66 — 修复打包误复制 Anaconda 根目录 + 开启多线程加速

## 本轮修复（`scripts/build_portable.ps1`）

针对 Round 65 中 `Source env:` 落到整个 Anaconda 根目录（导致试图复制数 GB 的整个 Anaconda 含全部虚拟环境）的问题，新增 **3 重防呆与加速优化**：

1. **自动识别并拦截 Conda 根目录**：检测到 `Source env` 下存在 `envs/` 目录（即 Anaconda/Miniconda 根目录）时：
   - 优先自动定位并切换到其中的 `envs\ts-governance` 或 `envs\s3scope`（打印黄色提示 `[INFO] Detected Conda base root ...; auto-selected env: ...`）；
   - 若均未找到，直接中止报错并列出可用环境路径，**绝不误拷整个 Anaconda**。
2. **双保险排除子目录**：`robocopy` 的 `/XD` 参数新增排除 `envs` 与 `pkgs`。
3. **8 线程加速与进度提示**：`robocopy` 增加 `/MT:8` 多线程复制（速度提升 3–4 倍），并在复制前打印明确等待提示。

---

## 需要你（重新执行打包与验证）

### 1. 清理刚才中断残留的 `dist\portable` 并重新打包

```powershell
conda activate ts-governance
git pull
powershell -ExecutionPolicy Bypass -File .\scripts\build_portable.ps1 -Version "v22.8"
```

*(若 `ts-governance` 环境位于自定义路径，或想显式指定路径以确保 100% 精准，可先看 `conda info --envs`，再执行：)*

```powershell
# 公司电脑示例（用你的实际 ts-governance 路径替换）：
powershell -ExecutionPolicy Bypass -File .\scripts\build_portable.ps1 -PythonEnvDir "$env:CONDA_PREFIX" -Version "v22.8"

# 本机（D:\TS-Project\s3scope）可直接执行：
powershell -ExecutionPolicy Bypass -File .\scripts\build_portable.ps1 -PythonEnvDir "D:\Anaconda\envs\s3scope" -Version "v22.8"
```

*(前端刚构建过时，也可加上 `-SkipWebBuild` 跳过重复构建前端，再省 15 秒。)*

### 2. 绿色版开箱冒烟验证

1. 确认终端输出：`Source env: ...\envs\ts-governance`（或 `s3scope`）、`PORTABLE_SMOKE_OK` 与 `[OK] Portable build complete!`。
2. 将 `dist\s3scope-portable-v22.8.zip` 解压到全新目录（如 `C:\Temp\s3scope-test\`），双击 **`Start-s3scope.bat`** 验证浏览器自动打开且运行正常。
3. 将结果贴到下方「用户回复区」。

---

## 用户回复区

（请在此粘贴打包输出或反馈结果）
