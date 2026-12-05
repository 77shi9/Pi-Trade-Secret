# Round 16 — v9.2 性能二段发布（每次版本变更 = 一个新 round）

## Pi 做了什么（v9.2）

1. **core/http.py 新增 `batch_json`**：Graph $batch 封装——20 个子请求合并
   为 1 个 POST；子请求限流（429/503/5xx）自动重批 ≤3 轮；结果保持请求顺序。
2. **scan/expansion.py 两个新接口**：
   - `resolve_graph_ids`：惰性 id 解析，支持注入线程池并行执行
   - `expand_permissions_batch`：批量权限读取；子请求 404 自动重寻址一次；
     客户端无 batch 能力时自动顺序回退（兼容旧测试）
3. **scan/discovery.py 组成员并发**：56 个组的成员请求按 4 路线程池并行
   （系统组在派发前已跳过）。
4. **scan/scanner.py**：ThreadPoolExecutor(max_workers=4) 贯穿全程；
   批量请求计入"权限"阶段耗时。
5. 51 个离线测试全过（新增：批量与顺序模式基线一致性对照、子 404 错误记录）。

## 希望得到什么（公司电脑验证）

在 BPHE 大站点上对照实测，验证性能二段效果：

```powershell
git pull
python cli.py scan https://danfoss.sharepoint.com/sites/BPHERDEEngineering
```

**对照目标**（BPHE 202,881 对象）：

| 指标 | v8.1 首扫 | v9.0 | v9.2 预期 |
| --- | --- | --- | --- |
| API 请求 | 1359 | 411 | ~370 |
| 耗时 | 74.5 分 | 18.2 分 | **~5-6 分钟** |
| 状态 | partial | success | success |

**重点看新的阶段耗时行**：
```
阶段耗时    枚举 Xs / 权限 Xs / id映射 Xs / 组 Xs / 其他 Xs
```
这是 v8.2 修复后第一次在真实大站点生效——验证"权限获取"是否如预期
被 $batch 压缩（应从分钟级降到秒级）。

完成后把完整输出贴到本文件回复区：

```powershell
git add CHAT
git commit -m "round 16 回复"
git push
```

**后续分支**：
- 若达到预期 → 性能优化收官，进入前端阶段（FastAPI + Vue3）
- 若权限阶段未明显下降 → 检查 $batch 是否实际启用（可能是回退路径）

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 16 回复"` → `git push`）


============================================================
站点        BPHE RDE Engineering
对象        202881 个 (站点 1 / 库 1 / 文件夹 21292 / 文件 181587)
独立作用域  101 个 (站点 1 / 库 1 / 文件夹 39 / 文件 60)  ← 例外权限
继承率      99.95%  (202780 个对象未读取权限)
权限读取    1 次（仅独立作用域）
API 请求    317 次
阶段耗时    枚举 886.34s / 权限 1.07s / id映射 68.56s / 组 2.81s / 其他 0s
授权        角色授权 1198 行 / 共享链接 41 条 / 站点组 56 组 4 成员
数据库      C:\Python_Projects\Pi\Pi-Trade-Secret\data\governance.sqlite3
运行        20261205T100447_721852  状态 success  耗时 922.1s  错误 0
============================================================