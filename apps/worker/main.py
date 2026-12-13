import asyncio
import json
import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

from sqlalchemy import select

from apps.agent.probe import check, request
from apps.worker.discovery import fetch_map, import_paths
from apps.worker.tasks import accept, finish, schedule, take
from packages.core.db import Delivery, Site, now, read, tx

log = logging.getLogger("ficuspulse")


def send(channel, config, body):
    text = f"FicusPulse · {body['monitor']} · {body['type']} {body['event']} · {body['detail']}"
    if channel == "email":
        msg = EmailMessage()
        msg["From"] = config["sender"]
        msg["To"] = config["recipient"]
        msg["Subject"] = text[:180]
        msg.set_content(text)
        with smtplib.SMTP(config["host"], int(config.get("port", 587)), timeout=12) as server:
            server.starttls(context=ssl.create_default_context())
            if config.get("username"):
                server.login(config["username"], config["password"])
            server.send_message(msg)
        return
    if channel == "telegram":
        url = "https://api.telegram.org/bot" + config["token"] + "/sendMessage"
        body = dict(chat_id=config["chat"], text=text)
    else:
        url = config["url"]
    response, _ = request(
        url, 12, body=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    if not response["ok"]:
        raise RuntimeError(response["reason"])


async def deliver(channel):
    with tx() as s:
        d = s.scalar(
            select(Delivery)
            .where(Delivery.channel == channel, Delivery.due <= now(), Delivery.status == "queued")
            .order_by(Delivery.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if not d:
            return
        d.due = now() + 90
        config = read(s, "channels", {}).get(channel)
        if not config:
            d.status = "disabled"
            return
        body = d.body
        id = d.id
    error = None
    try:
        await asyncio.to_thread(send, channel, config, body)
    except Exception as e:
        error = type(e).__name__
    with tx() as s:
        d = s.get(Delivery, id)
        d.attempts += 1
        d.error = error
        d.status = ("failed" if d.attempts >= 6 else "queued") if error else "sent"
        d.due = now() + min(3600, 10 * 2**d.attempts)


async def discovery():
    with tx() as s:
        site = s.scalar(
            select(Site)
            .where(Site.next_sync <= now(), Site.sitemap != "")
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if not site:
            return
        site.next_sync = now() + 86400
        ident = site.id
    try:
        paths = await asyncio.to_thread(fetch_map, site.origin, site.sitemap)
        with tx() as s:
            import_paths(s, s.get(Site, ident), paths)
    except Exception as e:
        with tx() as s:
            s.get(Site, ident).error = type(e).__name__


async def local(mode):
    with tx() as s:
        jobs = take(s, "local", mode, 1 if mode == "browser" else 10)

    async def run(job):
        result = await check(job["payload"])
        with tx() as s:
            accept(s, "local", job["id"], result)

    await asyncio.gather(*(run(j) for j in jobs))


async def tick():
    with tx() as s:
        t = now()
        finish(s, t)
        schedule(s, t)


async def loop(func, *args):
    while True:
        try:
            await func(*args)
        except Exception:
            log.exception("Worker task failed: %s", func.__name__)
        await asyncio.sleep(1)


async def main():
    if os.getenv("FICUSPULSE_DEMO") == "1":
        raise SystemExit("Demo is read only")
    await asyncio.gather(
        loop(tick),
        loop(local, "http"),
        loop(local, "browser"),
        loop(discovery),
        *[loop(deliver, c) for c in ("email", "telegram", "webhook")],
    )


if __name__ == "__main__":
    asyncio.run(main())
