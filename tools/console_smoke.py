"""Playwright smoke: Console selective-cleanup flow end-to-end (headless).

Seeds a fake-baseline DB, boots a real uvicorn server, drives the built
frontend: member list -> click member -> permission list renders -> path
toggle (short <-> full) -> tick a grant -> generate plan -> dry-run preview.
Catches template-runtime errors that unit tests cannot see (the v21.1/v21.2
class of bug).
"""
import re
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playwright.sync_api import sync_playwright

from scan.scanner import run_scan
from server.app import create_app
from tests.test_m1_scanner import FakeClient

FULL = "/sites/TS/Docs/sub"
SHORT = "sub"


def main() -> int:
    tmp = tempfile.mkdtemp()
    db_path = str(Path(tmp) / "governance.sqlite3")
    run_scan("https://danfoss.sharepoint.com/sites/TS", db_path, client=FakeClient())

    from server.app import create_app
    import uvicorn
    app = create_app(db_path, "https://danfoss.sharepoint.com/sites/TS",
                     scan_client=FakeClient())
    config = uvicorn.Config(app, port=8777, log_level="warning")
    srv = uvicorn.Server(config)
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(50):
        if srv.started:
            break
        time.sleep(0.2)

    base = "http://127.0.0.1:8777"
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

        # 2. click the writer member -> permission list must render (v21.2 bug)
        page.locator(".pick-row", has_text="writer@danfoss.com").first.click()
        page.wait_for_selector("text=权限清单 —", timeout=8000)
        assert page.locator("text=直接授权（1）").count() == 1, "grants section missing"

        # 3. path shows SHORT by default; click toggles to FULL; click again back
        page.wait_for_selector(".path-text", timeout=5000)
        texts = page.locator(".path-text").all_inner_texts()
        assert any(t == SHORT for t in texts), f"short path missing: {texts}"
        assert not any("/" in t for t in texts), f"expected all short: {texts}"
        page.locator(".path-text", has_text=re.compile(rf"^{re.escape(SHORT)}$")).first.click()
        page.wait_for_selector(f'.path-text:has-text("{FULL}")', timeout=5000)
        texts = page.locator(".path-text").all_inner_texts()
        assert any(FULL in t for t in texts), f"full path missing after toggle: {texts}"
        page.locator(".path-text", has_text=re.compile(f"^{re.escape(FULL)}$")).first.click()
        page.wait_for_selector(f'.path-text:has-text("{SHORT}")', timeout=5000)

        # 4. tick the grant -> selection count
        page.locator(".el-table__row .el-checkbox").first.click()
        page.wait_for_selector("text=已勾选 1 项", timeout=5000)

        # 5. generate plan -> dialog with preview table -> dry-run
        page.locator("button", has_text="生成清理方案").first.click()
        page.wait_for_selector("text=清理方案预览", timeout=8000)
        assert page.locator("text=delete_role_assignment").count() >= 1
        page.locator("button", has_text="仅预览（dry-run）").first.click()
        page.wait_for_selector("text=预览完成", timeout=8000)

        browser.close()

    srv.should_exit = True
    time.sleep(0.5)
    if errors:
        print("BROWSER ERRORS:")
        for e in errors[:10]:
            print(" ", e)
        return 1
    print("Console smoke PASS: list -> click -> grants render -> path toggle "
          "(short<->full) -> tick -> plan -> dry-run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
