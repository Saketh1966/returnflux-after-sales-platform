"""Real E2E server + Playwright Chromium verification & screenshot for ReturnFlux v2."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main() -> None:
    port = find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        env.pop(k, None)
    env["NO_PROXY"] = "127.0.0.1,localhost"
    env["PYTHONPATH"] = str(ROOT)

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "source.returnflux.api:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        ready = False
        with httpx.Client(trust_env=False, timeout=5.0) as client:
            for _ in range(45):
                try:
                    if client.get(f"{base_url}/api/health").status_code == 200:
                        ready = True
                        break
                except Exception:
                    pass
                time.sleep(0.5)
        if not ready:
            raise RuntimeError("ReturnFlux server failed to start")

        chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        console_errors: list[str] = []
        page_errors: list[str] = []

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                executable_path=chrome_path if Path(chrome_path).exists() else None,
                args=["--no-proxy-server", "--disable-gpu"],
            )
            page = browser.new_page(viewport={"width": 1440, "height": 1080})
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            page.goto(base_url, wait_until="networkidle")
            page.wait_for_selector("#orderSelect option", state="attached", timeout=15000)
            page.click("#submitReturnBtn")
            page.wait_for_timeout(500)
            page.locator("button:has-text('Escalate')").first.click()
            page.wait_for_timeout(400)

            svgs = page.locator(".js-plotly-plot svg").count()
            rows = page.locator("#returnsBody tr").count()
            assert svgs >= 2
            assert rows >= 1

            shot = ROOT / "reports" / "ui_dashboard.png"
            shot.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(shot), full_page=True)
            browser.close()

        if console_errors or page_errors:
            raise RuntimeError(f"Browser errors: console={console_errors}, page={page_errors}")
        print(f"E2E smoke PASSED: return_rows={rows}, plotly_svgs={svgs}, console_errors=0, page_errors=0")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    main()
