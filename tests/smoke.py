"""Run against an empty, disposable database and a built frontend."""

import os
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
from playwright.sync_api import sync_playwright

base = "http://127.0.0.1:18410"
fixture = "http://127.0.0.1:18412"
setup = secrets.token_urlsafe(24)
password = secrets.token_urlsafe(24)
env = {**os.environ, "FICUSPULSE_ALLOWED_HOSTS": "127.0.0.1:18412", "FICUSPULSE_SETUP_KEY": setup}


class Site(BaseHTTPRequestHandler):
    site_token = ""

    def do_GET(self):
        if self.path == "/slow":
            time.sleep(0.35)
        self.send_response(503 if self.path == "/outage" else 200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        if self.path.startswith("/account/"):
            self.wfile.write(
                f'<script referrerpolicy="no-referrer" defer src="{base}/rum.js" data-site="{self.site_token}"></script>'.encode()
            )
        self.wfile.write(b'<body><b id="ready">FicusPulse fixture</b></body>')


def run():
    processes = []
    server = ThreadingHTTPServer(("127.0.0.1", 18412), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def start(*args):
        p = subprocess.Popen([sys.executable, "-m", *args], env=env)
        processes.append(p)
        return p

    try:
        for restart in [False, True]:
            p = start("uvicorn", "apps.api.main:app", "--port", "18410", "--log-level", "warning")
            for _ in range(60):
                try:
                    if httpx.get(base + "/api/v1/session").is_success:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.2)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None)
                page = browser.new_page()
                page.set_default_timeout(6000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(base)
                if not restart:
                    page.locator("[name=setup_key]").fill(setup)
                page.locator("[name=password]").fill(password)
                page.locator("form button").click()
                page.locator("nav").wait_for()
                if restart:
                    page.get_by_text("Checkout", exact=True).first.wait_for()
                    assert (
                        page.request.get(base + "/api/v1/overview").json()["monitors"][0]["count"]
                        > 0
                    )
                    print("Restart preserved monitor history")
                    return
                page.get_by_text("Add monitor", exact=True).first.click()
                page.locator("input[name=name]").fill("Checkout")
                page.locator("input[name=url]").fill(fixture + "/slow")
                page.locator("input[type=checkbox]").last.check()
                page.get_by_text("Start monitoring").click()
                page.get_by_text("Checkout", exact=True).first.wait_for()
                for name, path in [("Outage", "/outage"), ("Home", "/")]:
                    res = page.request.post(
                        base + "/api/v1/monitors",
                        data={"name": name, "url": fixture + path},
                        headers={"X-FicusPulse": "1"},
                    )
                    assert res.ok, res.text()

                def post(path, body):
                    result = page.request.post(
                        base + "/api/v1/" + path, data=body, headers={"X-FicusPulse": "1"}
                    )
                    assert result.ok, result.text()
                    return result.json()

                env.update(
                    FICUSPULSE_SERVER=base,
                    FICUSPULSE_AGENT_KEY=post("agents", dict(name="Second", lat=30, lng=30))["key"],
                )
                post(
                    "monitors",
                    dict(
                        name="Regional",
                        url=fixture + "/",
                        settings=dict(regions=["Second", "local"]),
                    ),
                )
                post(
                    "monitors",
                    dict(
                        name="Browser",
                        url=fixture + "/",
                        settings=dict(selector="#ready", timeout=15),
                    ),
                )
                start("apps.agent.main")
                start("apps.worker.main")
                post("sites", dict(origin=fixture))
                site = page.request.get(base + "/api/v1/pages").json()["sites"][0]
                Site.site_token = site["token"]
                post("sites/" + str(site["id"]) + "/routes", dict(path="/account/:id"))
                route = page.request.get(base + "/api/v1/pages").json()["routes"][0]
                post("route/" + str(route["id"]) + "/private", {})
                visitor = browser.new_page()
                captured = []
                visitor.on(
                    "request",
                    lambda r: (
                        captured.append((r.post_data, r.headers.get("referer")))
                        if r.url.endswith("/events") and r.method == "POST"
                        else None
                    ),
                )
                visitor.goto(fixture + "/account/123?ref=mail")
                visitor.wait_for_timeout(900)
                visitor.locator("#ready").click()
                visitor.wait_for_timeout(300)
                visitor.goto("about:blank")
                visitor.wait_for_timeout(500)
                visitor.close()
                metrics = page.request.get(base + "/api/v1/pages").json()["routes"][0]["metrics"]
                print("RUM metrics:", [m["metric"] for m in metrics])
                assert metrics and all(m["path"] == "/account/:id" for m in metrics)
                assert captured and all(
                    "/account/123" not in v and "ref=mail" not in v and not ref
                    for v, ref in captured
                )

                for _ in range(30):
                    rows = page.request.get(base + "/api/v1/overview").json()["monitors"]
                    if all(m["count"] for m in rows):
                        break
                    time.sleep(0.3)
                print([(m["name"], m["p50"], m["state"]) for m in rows], flush=True)
                assert (
                    rows[0]["p50"] >= 300
                    and rows[1]["state"] == "down"
                    and all(row["state"] == "up" for row in rows[2:])
                )
                assert (
                    page.request.get(base + "/api/v1/overview?region=Second").json()["monitors"][0][
                        "p50"
                    ]
                    is not None
                )
                page.reload()
                page.locator("canvas").first.wait_for()
                page.locator("nav").get_by_text("Dashboards").click()
                page.get_by_text("Edit layout").click()
                page.get_by_label("Add widget").select_option("Heatmap")
                page.get_by_text("Save", exact=True).click()
                page.get_by_text("Edit layout").wait_for()
                page.reload()
                page.locator("nav").get_by_text("Dashboards").click()
                page.get_by_text("Heatmap", exact=True).first.wait_for()
                assert not errors, errors
                browser.close()
            p.terminate()
            p.wait(timeout=10)
    finally:
        for proc in processes:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    run()
