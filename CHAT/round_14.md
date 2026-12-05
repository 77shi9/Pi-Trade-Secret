# Round 14 — 2026-11-30

## Round 12/13 闭环确认 ✅

zhangzhifeng 最终状态：direct_grants=0 / link_recipient=0 / 组残留=1（Owners，
手动层，按定论保留）。与 xuguifang 案例（全零残留）互补，两个案例覆盖
自动化边界全部形态：

| 案例 | 授权 | 链接 | 组 |
| --- | --- | --- | --- |
| xuguifang | 自动 ✅ | 手动 ✅ | 手动 ✅ |
| zhangzhifeng | 自动 ✅ | 自动 ✅ | 手动（定论形态） |

**治理闭环实证素材齐备。**

## Pi 接下来做什么（v9.0 性能三件套，已开工）

1. **Graph id 复用**：扫描时优先读库内 `permission_scopes.graph_item_id`，
   仅为新增作用域做 delta/路径寻址 → 二次扫描跳过全量 delta
2. **$batch 合并**：权限读取 20 合 1（800 次读取 → 40 次批量请求）
3. **并发执行**：4~6 路 + 现有 429 退避

目标：10 万文件 21 分钟 → 3~4 分钟。完成后公司侧跑一次对照实测。

## 需要你（公司电脑）

暂无任务，等 v9.0 交付后再安排对照实测。可顺手做：

```powershell
git pull    # 同步 v8.1（模块独立性修正）
```

## 用户回复区

（写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 14 回复"` → `git push`）


---

## 补充：正式数据库扫描命令（只建清单，不做清理）

### 第 0 步：同步 + 清理旧数据（可选）

```powershell
cd C:\Python_Projects\Pi\Pi-Trade-Secret
git pull

# 可选：清理旧快照/测试数据（保留最近 10 个快照 + 删陈旧行）
python cli.py prune

# 若想要全新空白底账：直接删除 data\governance.sqlite3 重新开始
```

### 第 1 步：正式扫描（建立权限底账）

```powershell
python cli.py scan https://danfoss.sharepoint.com/sites/TradeSecret
```

检查点：
- `状态 success`（不是 partial）
- `对象 119 个 / 独立作用域 9+ 个`（新建过文件夹则数字更大）
- `权限读取 = 独立作用域数`（多扫了继承对象就是 bug）
- 耗时 ~30 秒，错误 0

### 第 2 步：固化基线快照

```powershell
python cli.py snapshot create --trigger "正式底账 v1 - 2026-11-30"
python cli.py snapshot list
```

检查点：快照行数 ≈ 授权行数 + 组成员数 + 链接数（约 80~90 行）。
这是"清理前后对比"的起点。

### 第 3 步：抽检验证数据质量

```powershell
python cli.py status

# 抽查成员（与 SharePoint 网页人工比对）
python cli.py query yong.hu@danfoss.com
python cli.py query zhangzhifeng@danfoss.com

# 文本转储（留档 + 推给 Pi）
python cli.py dump > results\formal_scan_dump.txt
```

检查点：query 结果与网页实际权限人工比对——重点核对一个"应该有权限"
和一个"应该没有权限"的成员。

### 第 4 步：推回结果

```powershell
git add results\formal_scan_dump.txt
git commit -m "正式底账扫描结果"
git push
```

### 明确不做（本次只建清单）

| 命令 | 本次为何不用 |
| --- | --- |
| plan / apply | 权限清理——本次只建清单 |
| verify | 会触发复扫（留给以后清权后用） |

### 数据去向

全部落在 `data\governance.sqlite3`（本地，不入 git）：
objects 表 119 个文件全路径、9 个作用域的全部授权、组成员、链接收件人。
这是后续前端和任何清权动作的唯一数据源。

程序开始扫描时间         程序结束扫描时间        程序总共扫描时间  
2026-11-30 16：17       2026-11-30 17:30:37        4469s


============================================================
站点        BPHE RDE Engineering
对象        202742 个 (站点 1 / 库 1 / 文件夹 21272 / 文件 181468)
独立作用域  101 个 (站点 1 / 库 1 / 文件夹 39 / 文件 60)  ← 例外权限
继承率      100.0%  (202641 个对象未读取权限)
权限读取    100 次（仅独立作用域）
API 请求    1359 次
授权        角色授权 1198 行 / 共享链接 41 条 / 站点组 56 组 69 成员
数据库      C:\Python_Projects\Pi\Pi-Trade-Secret\data\governance.sqlite3
运行        20261130T081606_650f22  状态 partial  耗时 4469.4s  错误 50

