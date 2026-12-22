# s3scope 用户手册（简版）

> 面向使用者。开发者文档见 README.md 与 RELEASE_LOG.txt。

## 1. 环境准备（一次性，IT 协助）

前提：Windows + conda（Anaconda/Miniconda）+ Node.js 18+；账号是目标站点的 Site Owner。

```powershell
cd <仓库目录>
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

## 2. 启动

```powershell
conda activate s3scope
python -m server        # 浏览器打开 http://127.0.0.1:8000
```

## 3. 日常流程

| 想做什么 | 去哪里 | 怎么做 |
| --- | --- | --- |
| 建权限底账 | 仪表盘 | 粘贴站点 URL → 启动扫描 |
| 查"谁能访问什么" | 成员权限查询 / 文件访问查询 | 搜成员或文件 |
| 看哪里有例外权限 | 例外权限树 | 红色"独立权限"标签即断链点 |
| 保护敏感目录 | 白名单合规 | 新建区域 → 从当前权限导入 → 核查 |
| 清理越权 | 治理操作台 或 白名单页 | 勾选 → 生成方案 → 预览 → 确认执行 |
| 查操作记录 | 治理操作日志 | 筛选/翻页；可撤销（见下） |
| 撤销一次清理 | 治理操作日志 | 展开行 → 撤销此清理（预览后确认） |
| 定位分享链接 | 链接解析 | 粘贴 /:o:/ 分享链接 → 存储地址 |

## 4. 安全规则（务必了解）

- 所有清理**默认预览（dry-run）**，点"确认执行"才写入；每步入审计日志
- 组授权移除影响**组内全部成员**，界面会提示影响面
- "已确认"的白名单违规 ≠ "已清理"——清理要以生成方案执行为准

## 5. 常见问题

| 现象 | 处理 |
| --- | --- |
| `No module named 'fastapi'` | 忘了 `conda activate s3scope` |
| 浏览器登录失败/403 | 租户策略变化，找 IT 注册自有应用 |
| 成员数比 SharePoint 少 | 可能是嵌套安全组（记录在册，展开需管理员同意） |
| 扫描显示"部分完成" | 重新扫描即可；趋势图中以橙色散点区分 |

## 6. 维护

- 每周自动任务（扫描→快照→白名单核查）：`scripts\install_schedule.ps1`
- 数据库：`data\governance.sqlite3`（单文件，可直接用 DB Browser 查看；
  视图 v_members / v_granted_folders / v_grant_details / v_groups 已内置）
- 版本回滚：`git tag -l` → `git checkout <tag>`
