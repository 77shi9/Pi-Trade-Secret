# Round 18 — v10.0 M5：API 服务层完成

## Pi 做了什么

1. **server/ 目录（全新，后端零改动）**：
   - `app.py`：FastAPI 工厂 + 9 个 API 端点
   - `state.py`：线程安全的扫描任务注册表 + 进度镜像 Reporter
   - `__main__.py`：`python -m server` 一键启动（默认 127.0.0.1:8000）
2. **API 契约**：overview / member grants / snapshots(create,list,diff) /
   plans / apply（需 confirm）/ verify / scan（后台线程）/ scans 列表详情
3. **依赖**：新增 fastapi + uvicorn + httpx（现有依赖不变）
4. **实机验证**：uvicorn 启动 → /docs 200 → 后台扫描 success → 进度采集正常
5. 60 个测试全过（新增 9 个 API 测试）

## 希望得到什么

**暂无必须任务。** M5 是给 M6 前端用的地基，公司电脑可以：

```powershell
git pull
pip install fastapi "uvicorn[standard]" httpx
python -m server            # 启动后浏览器打开 http://127.0.0.1:8000/docs
```

在 /docs 页面可直接试用每个接口（Try it out）：
- `GET /api/overview` → 应返回你 BPHE 底账的统计
- `GET /api/members/<某邮箱>/grants` → 五段授权清单 JSON
- `POST /api/scan` → 触发一次后台扫描，再用
  `GET /api/scans/{run_id}` 观察进度变化

试完把感受/问题贴回回复区即可（接口设计有不符合直觉的地方现在改最便宜）。

## 用户回复区

（在这行下面写结果/备注；写完保存，然后：
`git add CHAT` → `git commit -m "round 18 回复"` → `git push`）

