"""Playwright smoke: Console selective-cleanup flow end-to-end (headless).

Seeds a fake-baseline DB, boots uvicorn on a test port, drives the real
built frontend: member list -> click member -> permission list renders ->
tick a grant -> generate plan -> dry-run preview. Catches template-runtime
errors that unit tests cannot see (the v21.1 class of bug).
"""
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playwright.sync_api import sync_playwright

from scan.scanner import run_scan
from tests.test_m1_scanner import FakeClient


def main() -> int:
    tmp = tempfile.mkdtemp()
    db_path = str(Path(tmp) / "governance.sqlite3")
    run_scan("https://danfoss.sharepoint.com/sites/TS", db_path, client=FakeClient())

    port = 8777
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "server.app:create_app",
         "--factory", "--port", str(port)],
        cwd=str(Path(__file__).resolve().parents[1]),
        env={"UVICORN_FACTORY_ARGS": f'{{"db_path": "{db_path}"}}'},
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    # The production __main__ wires db/site defaults; for the smoke we start a
    # tiny inline app instead of fighting CLI env plumbing.
    server.kill()

    from server.app import create_app
    import uvicorn
    app = create_app(db_path, "https://danfoss.sharepoint.com/sites/TS",
                     scan_client=FakeClient())
    config = uvicorn.Config(app, port=port, log_level="warning")
    srv = uvicorn.Server(config)
    import threading
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(50):
        if srv.started:
            break
        time.sleep(0.2)

    base = f"http://127.0.0.1:{port}"
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1500, "height": 900})
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console.error: {m.text}")
                if m.type == "error" else None)
        page.goto(f"{base}/#/console", wait_until="networkidle")
        time.sleep(1)

        # 1. member list visible
        page.wait_for_selector("text=直接授权", timeout=8000)
        assert page.locator(".pick-row").count() > 0, "member rows missing"

        # 2. click the writer member -> permission list must render (the v21.1 bug)
        page.locator(".pick-row", has_text="writer@danfoss.com").first.click()
        page.wait_for_selector("text=权限清单 —", timeout=8000)
        assert page.locator("text=直接授权（1）").count() == 1, "grants section missing"
        assert page.get_by_text("/sites/TS/Docs/sub").count() >= 1, "grant row missing"

        # 3. tick the grant -> selection count
        page.locator(".el-table__row .el-checkbox").first.click()
        page.wait_for_selector("text=已勾选 1 项", timeout=5000)

        # 4. generate plan -> dialog with preview table + dry-run
        page.locator("button", has_text="生成清理方案").first.click()
        page.wait_for_selector("text=清理方案预览", timeout=8000)
        assert page.locator("text=delete_role_assignment").count() >= 1
        page.locator("button", has_text="仅预览（dry-run）").first.click()
        page.wait_for_selector("text=预览完成", timeout=8000)

        browser.close()

    srv.should_exit = True
    t.join(timeout=5)
    if errors:
        print("BROWSER ERRORS:")
        for e in errors[:10]:
            print(" ", e)
        return 1
    print("Console smoke PASS: list -> click -> grants render -> tick -> plan -> dry-run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
