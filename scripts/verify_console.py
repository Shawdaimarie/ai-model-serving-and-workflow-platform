"""Opt-in browser smoke test against an isolated Northstar demo (no hosted writes).
Run: python3 scripts/verify_console.py [--screenshot /tmp/northstar.png]
Requires playwright and installed Chromium (or CHROMIUM_PATH).
"""
import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright, expect

parser = argparse.ArgumentParser()
parser.add_argument("--screenshot")
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
token = "isolated-browser-test-" + "x" * 40
with tempfile.TemporaryDirectory() as tmp:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {**os.environ, "HOST": "127.0.0.1", "PORT": str(port),
           "PLATFORM_DB": str(Path(tmp) / "console.db"),
           "PLATFORM_API_TOKEN": token, "MODEL_BACKEND": "demo"}
    with open(Path(tmp) / "server.log", "w+") as log:
        process = subprocess.Popen([sys.executable, "server.py"], cwd=root,
                                   env=env, stdout=log, stderr=log)
        try:
            for _ in range(100):
                try:
                    with socket.create_connection(("127.0.0.1", port), .1):
                        break
                except OSError:
                    time.sleep(.05)
            else:
                raise RuntimeError("Server failed to start")
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH", "/usr/bin/chromium"),
                                            args=["--no-sandbox"])
                page = browser.new_page(viewport={"width": 1280, "height": 1110})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(f"http://127.0.0.1:{port}")
                expect(page.get_by_role("alert")).to_contain_text("Operator access required")
                expect(page.get_by_text("Active requests", exact=True)).to_have_count(0)
                page.locator('[data-page="models"]').click()
                expect(page.get_by_role("alert")).to_contain_text("Operator access required")
                page.locator("#operator-token").fill(token)
                page.locator("#operator-connect").click()
                expect(page.locator("#connection-status")).to_have_text("Demo runtime")
                page.locator('[data-page="overview"]').click()
                expect(page.get_by_text("Generation rate unavailable")).to_be_visible()
                expect(page.get_by_text("No requests yet.", exact=False)).to_be_visible()
                print("PASS: auth gate, connection, honest empty state")
                page.get_by_role("button", name="Inference request").click()
                page.locator("#prompt").fill("Synthetic console verification")
                page.locator("#tenant").fill("browser-smoke")
                page.get_by_role("button", name="Submit request").click()
                expect(page.locator("#stream-status")).to_have_text("completed", timeout=15000)
                expect(page.locator("#token-output")).to_contain_text("demo", ignore_case=True)
                page.get_by_role("button", name="Close", exact=True).first.click()
                page.locator('[data-page="overview"]').click()
                expect(page.get_by_text("browser-smoke", exact=True)).to_be_visible()
                print("PASS: inference submission, authenticated event stream, dynamic request table")
                page.get_by_role("button", name="New workflow").click()
                page.locator("#workflow-prompt").fill("Draft a synthetic release note for local console verification.")
                page.get_by_role("button", name="Start run").click()
                expect(page.get_by_role("dialog")).to_be_visible()
                expect(page.locator(".workflow-steps")).to_be_visible()
                page.get_by_role("button", name="Close", exact=True).first.click()
                page.locator('[data-page="overview"]').click()
                expect(page.get_by_role("button", name="Review approvals")).to_be_visible(timeout=20000)
                expect(page.locator(".gate-notice")).to_be_visible()
                if args.screenshot:
                    page.screenshot(path=args.screenshot, full_page=True)
                page.get_by_role("button", name="Review approvals").click()
                expect(page.get_by_role("button", name="Approve & continue")).to_be_visible()
                page.get_by_role("button", name="Approve & continue").click()
                expect(page.get_by_text("No approvals waiting")).to_be_visible(timeout=15000)
                print("PASS: workflow approval gate and approval via UI")
                for route in ("deployments", "models", "requests", "workflows", "health"):
                    page.locator(f'[data-page="{route}"]').click()
                    expect(page.locator("#page-content .card").first).to_be_visible()
                page.locator('[data-page="overview"]').click()
                page.set_viewport_size({"width": 390, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile page overflow"
                expect(page.get_by_role("button", name="Inference request")).to_be_visible()
                print("PASS: navigation and 390px responsive layout")
                page.get_by_role("button", name="Operator access").click()
                page.locator("#operator-token").fill("invalid")
                page.locator("#operator-connect").click()
                expect(page.get_by_role("alert")).to_contain_text("Operator access required")
                expect(page.get_by_text("Active requests", exact=True)).to_have_count(0)
                assert not errors, errors
                print("PASS: invalid token clears prior protected data; no browser page errors")
                browser.close()
        finally:
            process.terminate()
            process.wait(timeout=10)
