# Round 52 — 分析：为什么 yong.hu 有 62 个"直接授权"（你只被授了一个文件夹）

## 结论先行

**62 条是真实存在的独立授权副本，不是扫描错误。** 根因是 SharePoint 的
**角色指派传播机制**：

1. 管理员在 `General`（该文件夹**有独立权限**）上给你授权 →
2. SharePoint 把这条角色指派**向下传播复制**到 General 之下**所有已断开继承的子作用域**
   的 ACL 里（`01_Technology`、`TD2402-Static freezing`、`competitor products`、
   `SANHUA`……每一个独立权限文件夹都收到一份副本）；
3. 每份副本在 Graph `/permissions` 里都是**该子作用域自己的非继承授权**
   （无 `inheritedFrom` 标记）；
4. 扫描器逐作用域读取权限，非继承条目才落库（带 inheritedFrom 的全部跳过）——
   所以 62 条 = 62 个独立作用域上**物理存在**的 yong.hu 授权。

**代码佐证**（scan/scanner.py 227-258 行）：只有 `not parsed["inherited"]` 的条目
才写入该作用域；继承条目全部跳过。也就是说，数据库里的一条"直接授权"
必然对应 SharePoint 里一条真实存在的独立 ACL 条目。

**你的截图本身就是佐证**：`General/01_Technology/TD2402-Static freezing/
competitor products/SANHUA` 这种深层路径出现了独立作用域（spgroup:3 owner）——
说明 General 子树里存在**大量断开继承的文件夹**，每一处都是传播副本的落点。

## 关键含义（这正是本项目存在的理由）

| 事实 | 后果 |
| --- | --- |
| 删除 General 上那一条授权，**不会**连带删除 62 条副本 | 副本是各作用域 ACL 里的独立条目，SharePoint 不会级联清理 |
| 这 62 条会让白名单核查全部报警 | 报警是**正确的**——它们确实独立存在，是真实的越权面 |
| 逐作用域清理是唯一途径 | 操作台"勾选 → 批量生成方案 → 一次执行"就是为此设计 |

这 62 条也是为什么"离职清权"在没有底账和批量工具时几乎不可能做对——
这正是项目立项时说的"例外权限随协作不断产生，缺乏系统性底账与清退手段"。

## 请你跑两条 SQL 验证分类（DB Browser 打开 data/governance.sqlite3）

```sql
-- ① 角色分布：看 62 条都是什么角色
SELECT roles, COUNT(*) FROM v_grant_details
WHERE principal_key = 'user:yong.hu@danfoss.com'
GROUP BY roles ORDER BY COUNT(*) DESC;

-- ② 路径清单：看这 62 条分布在哪些作用域
SELECT root_path, roles, permission_id FROM v_grant_details
WHERE principal_key = 'user:yong.hu@danfoss.com'
ORDER BY root_path;
```

**判读**：
- 绝大多数应为 `read`（管理员给你的是只读）→ 传播副本，真实、可清理
- 若出现空角色或 `Limited Access` 字样 → 遍历型系统标记（SharePoint
  为让你"穿过"中间层而打的标记，无害、不可单独清理；白名单核查已排除它们）
- 路径若全部在 General 子树内 → 完全吻合传播机制；若散布在子树外，
  说明历史上还有过其他直接授权（同样逐条处理）

## 建议的清理路径（等 ①② 结果确认后执行）

1. 治理操作台 → 选你自己（yong.hu）→ 权限清单按位置排序 →
   **全选 General 子树下的授权** → 生成方案 → 先 dry-run 核对影响面 →
   确认执行（apply 支持一次顺序执行几十条，全部入审计）
2. 执行后去白名单页重新"核查" → Tech 区域违规应大幅下降
3. 让管理员**重新**在 General 上给你授权？注意：新授权会再次传播——
   所以正确姿势是：**白名单里把 General 区域的允许名单加上你**（read），
   而不是依赖散落的直接授权

## 待你确认的可选改进（先分析不改）

- **A. 传播溯源标注**：权限清单里每条标注"↳ 与上级作用域同名同角色授权一致，
  疑似传播副本"（同主体在祖先独立作用域存在同角色授权时），帮助理解清理范围
- **B. Limited Access 隔离**：若验证发现遍历型条目混在清单里，在操作台
  默认折叠并标注"系统遍历标记，无需清理"
- **C. 白名单视角说明**：区域"允许名单"加上你之后，这 62 条立即从违规
  变为"合规"（名单内 + read ≤ write 上限）——清理与加白两条路线都通，
  推荐先加白再清理真正的越权项

回复 A/B/C 选择（或全要），下一轮实施。

## 用户回复区

（在这行下面写结果/备注，附上 ①② 的 SQL 结果；写完保存，然后：
`git add CHAT` → `git commit -m "round 52 回复"` → `git push`）
