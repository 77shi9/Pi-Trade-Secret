# Round 36 — v14.5 探测扩展：组收件人 + 角色切换（判定"组权限自动化"的最后两个未知点）

## Pi 做了什么

你的探测已实证 **4/4**：用户授权的 invite/读回/DELETE 全链路 200。

扩展探测脚本补测最后两个未知点（均为**净零操作**：临时授权→验证→回收）：
1. **W4/W5**：invite 收件人为 **Entra 组邮箱**（组内全员获得权限）→ 创建成功后回收
2. **W6/W7**：对用户授权做 **PATCH 角色切换**（read→write→回收）——
   验证"只读↔编辑"切换是否可自动化

## 希望得到什么（公司电脑）

```powershell
git pull
python probes\permission_write_probe.py --group-email BPHERDEEngineering@danfoss.onmicrosoft.com
# 组邮箱可换任意有邮箱的 Entra 组；不传 --group-email 则跳过组测试
git add results
git commit -m "round 36 回复"
git push
```

**判读表**（决定下一版功能范围）：

| 结果 | 含义 | 下一版 |
| --- | --- | --- |
| W4 PASS | Entra 组可自动授权 → "组权限规则引擎"覆盖 Entra 组 | 开发批量组权限功能 |
| W4 403 | Entra 组授权被拦 → 与 SP 组同待管理员 | 组功能待管理员同意 |
| W6 PASS | 只读↔编辑可自动切换 | 权限级别调整进规则引擎 |
| W6 400/403 | 角色切换受限 | 只读授权自动化 + 切换手动 |

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 36 回复"` → `git push`）

