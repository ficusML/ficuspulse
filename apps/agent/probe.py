"""One scheduled page check. Redirects must stay on the configured origin."""

import asyncio
import http.client
import ipaddress
import os
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit

import httpx


def target(url):
    u = urlsplit(str(httpx.URL(url)))
    if (
        u.scheme not in ("https", "http")
        or not u.hostname
        or u.username != None
        or u.password != None
        or u.fragment
        or len(url) > 2048
    ):
        raise ValueError("Expected HTTP(S) URL without credentials or fragment")
    if u.port not in (None, 80, 443) and u.netloc not in os.getenv(
        "FICUSPULSE_ALLOWED_HOSTS", ""
    ).split(","):
        raise ValueError("Custom port requires explicit host allowlist")
    return u


def address(u):
    port = u.port or (443 if u.scheme == "https" else 80)
    records = socket.getaddrinfo(u.hostname, port, type=socket.SOCK_STREAM)
    for rec in records:
        ip = ipaddress.ip_address(rec[4][0])
        if (not ip.is_global or ip.is_multicast) and u.netloc not in os.getenv(
            "FICUSPULSE_ALLOWED_HOSTS", ""
        ).split(","):
            raise ValueError("Non-public address requires explicit host allowlist")
    return sorted(records, key=lambda a: a[0] != socket.AF_INET)[0][4][:2]


def request(url, timeout=10, limit=0, body=None, headers=None):
    start = time.monotonic()

    def elapsed():
        return round(1000 * (time.monotonic() - start), 2)

    result = {"redirects": 0}
    original = target(url)
    for hop in range(5):
        u = target(url)
        if (original.scheme, original.netloc) != (u.scheme, u.netloc):
            raise ValueError("Cross-origin redirect: use the final URL")
        t = elapsed()
        addr = address(u)
        dns = elapsed()
        conn = http.client.HTTPConnection(
            u.hostname, u.port or (443 if u.scheme == "https" else 80), timeout=timeout
        )
        try:
            conn.sock = socket.create_connection(addr, timeout)
            tcp = elapsed()
            if u.scheme == "https":
                conn.sock = ssl.create_default_context().wrap_socket(
                    conn.sock, server_hostname=u.hostname
                )
                result["tls_expiry"] = int(
                    ssl.cert_time_to_seconds(conn.sock.getpeercert()["notAfter"])
                )
            tls = elapsed()
            conn.request(
                "GET" if body is None else "POST",
                (u.path or "/") + ("?" + u.query if u.query else ""),
                body=body,
                headers={"User-Agent": "FicusPulse/0.1", "Connection": "close", **(headers or {})},
            )
            response = conn.getresponse()
            result.update(
                dns=round(dns - t, 2),
                tcp=round(tcp - dns, 2),
                tls=round(tls - tcp, 2) if u.scheme == "https" else None,
                headers_ms=elapsed(),
                code=response.status,
                redirects=hop,
            )
            if (
                response.status in (301, 302, 307, 308, 303)
                and response.getheader("Location")
                and body is None
            ):
                url = urljoin(url, response.getheader("Location"))
                continue
            data = response.read(limit + 1) if limit else b""
            if limit and len(data) > limit:
                raise ValueError("Response exceeds size limit")
            ok = 200 <= response.status < 300
            result.update(ms=elapsed(), ok=ok, reason="" if ok else f"HTTP {response.status}")
            return result, data
        finally:
            conn.close()
    raise ValueError("Too many redirects")


async def browser(payload):
    from playwright.async_api import async_playwright

    u = target(payload["url"])
    await asyncio.to_thread(address, u)
    async with async_playwright() as pw:
        chrome = await pw.chromium.launch(
            executable_path=os.getenv("CHROMIUM_PATH") or None, headless=True
        )
        try:
            context = await chrome.new_context(service_workers="block")

            async def route(r):
                try:
                    dest = target(r.request.url)
                    if r.request.is_navigation_request() and dest.netloc != u.netloc:
                        return await r.abort()
                    await asyncio.to_thread(address, dest)
                except Exception:
                    return await r.abort()
                await r.continue_()

            await context.route("**/*", route)
            page = await context.new_page()
            start = time.monotonic()
            resp = await page.goto(
                payload["url"], wait_until="domcontentloaded", timeout=payload["timeout"] * 1000
            )
            await page.locator(payload["selector"]).first.wait_for(
                state="visible", timeout=payload["timeout"] * 1000
            )
            return dict(
                ok=resp.ok,
                reason="" if resp.ok else f"HTTP {resp.status}",
                code=resp.status,
                ms=round((time.monotonic() - start) * 1000, 2),
            )
        finally:
            await chrome.close()


async def check(payload):
    try:
        async with asyncio.timeout(payload["timeout"]):
            if payload.get("selector"):
                return await browser(payload)
            return (await asyncio.to_thread(request, payload["url"], payload["timeout"]))[0]
    except Exception as e:
        if payload.get("selector") and (
            "BrowserType.launch" in str(e) or isinstance(e, ImportError)
        ):
            return {"error": "Browser unavailable", "ok": None}
        reason = "Timed out" if "Timeout" in type(e).__name__ else type(e).__name__
        if isinstance(e, ValueError):
            reason = str(e)[:100]
        return {"ok": False, "reason": reason, "ms": None}
