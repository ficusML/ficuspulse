import asyncio
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from sqlalchemy import select

from apps.agent.probe import check
from apps.worker.discovery import fetch_map
from apps.worker.main import deliver
from apps.worker.tasks import accept, finish, schedule, take
from packages.core.db import Delivery, Incident, Slot, now, put, tx

base = "/api/v1/"


def test_api_flow(client):
    c = client
    assert (
        c.post(base + "monitors", json=dict(name="Home", url="https://store.example")).status_code
        == 200
    )
    assert (
        c.post(
            base + "monitors", json=dict(name="Bad", url="https://store.example?q=1")
        ).status_code
        == 400
    )
    key = c.post(base + "agents", json=dict(name="London", lat=51, lng=0)).json()["key"]
    assert c.post(
        base + "monitors",
        json=dict(
            name="Catalog", url="https://store.example/catalog", settings={"regions": ["London"]}
        ),
    ).is_success
    t = now()
    with tx() as s:
        schedule(s, t)
    headers = {"Authorization": "Bearer " + key}
    jobs = c.post(base + "agent/jobs", headers=headers).json()
    assert len(jobs) == 1
    for _ in range(2):
        assert c.post(
            base + "agent/results",
            headers=headers,
            json=dict(id=jobs[0]["id"], result={"ok": True, "ms": 280}),
        ).is_success
    with tx() as s:
        assert len(take(s, "local", "http")) == 1
        finish(s, t + 60)
    assert c.get(base + "overview").json()["monitors"][1]["count"] == 1
    regional = c.get(base + "overview?region=London").json()["monitors"]
    assert [(m["name"], m["p95"]) for m in regional] == [("Catalog", 280)]
    assert c.post(base + "monitors/1/pause").is_success
    assert c.post(base + "monitors/1/resume").is_success
    assert c.delete(base + "session").is_success
    assert c.get(base + "overview").status_code == 401


def test_delivery_recovery(client, monkeypatch):
    client.post(
        base + "monitors",
        json=dict(name="Store", url="https://store.example", settings={"recovery": 2}),
    )
    with tx() as s:
        put(
            s,
            "channels",
            {
                "email": {"host": "example"},
                "telegram": {"chat": "mock"},
                "webhook": {"url": "https://receiver.example"},
            },
        )
    for i, status in enumerate([False, True, False, True, True]):
        with tx() as s:
            t = now() + i * 60
            schedule(s, t)
            job = take(s, "local")[0]
            accept(s, "local", job["id"], dict(ok=status, ms=200))
            s.flush()
            finish(s, t)
    with tx() as s:
        inc = s.scalars(select(Incident)).one()
        assert inc.closed - inc.opened == 240
        assert s.query(Delivery).count() == 8
        assert s.query(Slot).count() == 5
    sent = []

    def mock(ch, config, body):
        sent.append(ch)
        if ch == "email":
            raise TimeoutError()

    monkeypatch.setattr("apps.worker.main.send", mock)
    for ch in ["telegram", "email", "webhook"]:
        asyncio.run(deliver(ch))
    assert sent == ["telegram", "email", "webhook"]
    with tx() as s:
        assert s.query(Delivery).filter_by(event="opened", status="sent").count() == 3
        assert (
            s.query(Delivery).filter_by(channel="email", event="opened").one().error
            == "TimeoutError"
        )


def test_privacy(client):
    c = client
    origin = "https://store.example"
    c.post(base + "sites", json=dict(origin=origin))
    site = c.get(base + "pages").json()["sites"][0]
    url = base + "rum/" + site["token"]
    headers = {"origin": origin}
    assert c.post(url + "/discover", headers=headers, json={"path": "/account/:id"}).is_success
    assert c.get(url, headers=headers).json() == []
    c.post(base + "route/1/private")
    payload = dict(
        route=1, path="/account/123", device="mobile", metric="LCP", measurement="a12345", value=500
    )
    assert c.post(url + "/events", headers=headers, json=payload).status_code == 400
    payload["path"] = "/account/:id"
    for n in (500, 700):
        payload["value"] = n
        assert c.post(url + "/events", headers=headers, json=payload).is_success
    metric = c.get(base + "pages").json()["routes"][0]["metrics"][0]
    assert metric["count"] == 1 and metric["p75"] == 700
    assert "123" not in metric["path"]
    assert (
        c.post(url + "/discover", headers=headers, json={"path": "/users/123"}).status_code == 400
    )


def test_board_version(client):
    body = {"name": "Test", "widgets": [{"kind": "Uptime"}]}
    assert client.post(base + "boards", json=body).is_success
    assert client.put(base + "boards/1", json=body).is_success
    assert client.put(base + "boards/1", json=body).status_code == 409


@pytest.fixture
def fixture_url(monkeypatch):
    class Site(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(503 if self.path == "/error" else 200)
            self.end_headers()
            if self.path == "/sitemap.xml":
                self.wfile.write(f"<urlset><url><loc>{url}/catalog</loc></url></urlset>".encode())
            else:
                self.wfile.write(b'<body><b id="hello">ok</b></body>')

    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    addr = "127.0.0.1:" + str(server.server_port)
    url = "http://" + addr
    monkeypatch.setenv("FICUSPULSE_ALLOWED_HOSTS", addr)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield url
    server.shutdown()
    server.server_close()


def test_real_local_probe(fixture_url):
    result = asyncio.run(check(dict(url=fixture_url, timeout=5)))
    assert result["code"] == 200 and result["ms"] > 0
    assert asyncio.run(check(dict(url=fixture_url + "/error", timeout=5)))["ok"] is False
    assert fetch_map(fixture_url, fixture_url + "/sitemap.xml") == {"/catalog"}


def test_browser_probe(fixture_url):
    import os

    if not os.getenv("RUN_BROWSER_TESTS"):
        pytest.skip("Set RUN_BROWSER_TESTS=1 after installing Chromium")
    r = asyncio.run(check(dict(url=fixture_url, selector="#hello", timeout=10)))
    assert r["ok"], r


def test_vital_history(client):
    origin = "https://store.example"
    client.post(base + "sites", json=dict(origin=origin))
    token = client.get(base + "pages").json()["sites"][0]["token"]
    client.post(base + "sites/1/routes", json={"path": "/products/:id"})
    client.post(base + "route/1/public")
    for n, path in enumerate(["/products/42", "/products/87"]):
        response = client.post(
            base + "rum/" + token + "/events",
            headers={"origin": origin},
            json=dict(
                route=1,
                path=path,
                device="mobile",
                metric="LCP",
                measurement=f"sample-{n}",
                value=1000 + 100 * n,
            ),
        )
        assert response.is_success
    hist = client.get(
        base + "routes/1/history", params=dict(path="/products/42", metric="LCP", hours=24)
    ).json()
    assert len(hist) == 24 and hist[-1]["mobile"] == 1000 and hist[-1]["desktop"] is None
    assert all(r["mobile"] is None for r in hist[:-1])
