"""Generate fictional data only in the isolated demo database."""

import math
import os
import random

from sqlalchemy import insert

from apps.api.main import Settings
from packages.core.db import (
    Agent,
    Base,
    Config,
    Delivery,
    Incident,
    Job,
    Monitor,
    Route,
    Site,
    Slot,
    Vital,
    engine,
    now,
    tx,
)


def seed():
    if os.getenv("FICUSPULSE_DEMO") != "1" or not str(engine.url).endswith("ficuspulse-demo.db"):
        raise SystemExit("Set FICUSPULSE_DEMO=1 and select an isolated ficuspulse-demo.db")
    Base.metadata.create_all(engine)
    with tx() as s:
        if s.get(Config, "fixture"):
            return
        if s.query(Monitor).first() or s.get(Config, "owner"):
            raise SystemExit("Not a demo database")
        s.add(Config(key="fixture", data=True))
        t = now()
        rng = random.Random(243)
        for name, lat, lng in [("Virginia", 38, -78), ("Singapore", 1.3, 103.8)]:
            s.add(Agent(name=name, lat=lat, lng=lng, seen=t))
        regions = ["local", "Virginia", "Singapore"]
        origin = "https://store.example"
        site = Site(
            origin=origin, token="example", sitemap=origin + "/sitemap.xml", last_sync=t - 820
        )
        s.add(site)
        s.flush()
        items = [
            ("Storefront", "/", 182),
            ("Product catalog", "/products", 235),
            ("Checkout", "/checkout", 365),
            ("Search API", "/api/search", 117),
            ("Help center", "/help", 146),
            ("Shopping cart", "/cart", 212),
        ]
        slots = []
        jobs = []
        samples = []
        sid = 0
        for i, (name, path, base) in enumerate(items):
            settings = Settings(interval=300, regions=regions, anomaly=True).model_dump()
            m = Monitor(
                name=name,
                url=origin + path,
                settings=settings,
                due=t + 300,
                created=t - 30 * 86400,
                state="up",
            )
            s.add(m)
            s.flush()
            for age in [*range(30 * 86400, 86400, -3600), *range(86400, 0, -300)]:
                seconds = 3600 if age > 86400 else 300
                ts = t - age
                sid += 1
                x = age / 3600
                wave = (
                    1
                    + 0.13 * math.cos(x * 1.6)
                    + 0.07 * math.sin(5.2 * x + i)
                    + 0.09 * math.sin(x * 0.55)
                    + rng.gauss(0, 0.055)
                )
                for peak, amp in [(20, 0.5), (14, 0.74), (9, 0.5), (4.5, 0.4), (1.6, 0.18)]:
                    wave += amp * math.exp(-(((x - peak) / 0.52) ** 2))
                ms = round(base * wave, 1)
                down = (i == 2 and 8.5 < x <= 8.84) or (i == 3 and 18.5 < x <= 18.67)
                missing = i == 4 and 11.5 < x <= 11.84
                state = "unknown" if missing else "down" if down else "up"
                slots.append(
                    dict(
                        id=sid,
                        mid=m.id,
                        ts=ts,
                        seconds=seconds,
                        policy={},
                        complete=True,
                        state=state,
                        ms=None if down or missing else ms,
                        anomalous=ms > base * 1.7,
                        reason="HTTP 503" if down else "",
                    )
                )
                for k, reg in enumerate(regions):
                    result = (
                        dict(ok=None)
                        if missing
                        else dict(
                            ok=not down,
                            reason="HTTP 503" if down else "",
                            ms=round(ms * (0.86 + 0.14 * k), 1),
                            code=503 if down else 200,
                            dns=12,
                            tcp=22,
                            tls=32,
                            headers_ms=ms * 0.8,
                            tls_expiry=t + 26 * 86400,
                        )
                    )
                    jobs.append(dict(slot=sid, region=reg, deadline=ts + seconds, result=result))
            if i in (2, 3):
                start = t - (31800 if i == 2 else 67200)
                inc = Incident(
                    mid=m.id,
                    kind="Availability",
                    opened=start,
                    closed=start + (1800 if i == 2 else 1200),
                    detail="HTTP 503 · all regions",
                )
                s.add(inc)
                s.flush()
                for event, at in [("opened", start), ("resolved", inc.closed)]:
                    s.add(
                        Delivery(
                            channel="inbox",
                            incident=inc.id,
                            event=event,
                            body=dict(
                                time=at, monitor=name, detail=inc.detail, event=event, type=inc.kind
                            ),
                            due=at,
                            status="sent",
                        )
                    )
        for n, path in enumerate(
            ["/", "/products/:id", "/checkout", "/help", "/promotions", "/blog/:id"]
        ):
            route = Route(
                site=site.id,
                path=path,
                sources=["Sitemap", "RUM"] if n != 5 else ["RUM"],
                mode="public" if n < 4 else "pending",
            )
            s.add(route)
            s.flush()
            if n >= 4:
                continue
            for j in range(1200):
                p = path.replace(":id", str([42, 87, 103][j % 3]))
                slow = p.endswith("/42") and j % 2
                for key, base in [
                    ("LCP", 4400 if slow else 1510),
                    ("CLS", 0.06),
                    ("INP", 226 if slow else 103),
                ]:
                    samples.append(
                        dict(
                            site=site.id,
                            route=route.id,
                            path=p,
                            device="mobile" if j % 2 else "desktop",
                            metric=key,
                            value=round(base * rng.uniform(0.8, 1.3), 3),
                            measurement=f"demo-{n}-{j}",
                            ts=t - rng.randrange(86400),
                        )
                    )
        for table, rows in [(Slot, slots), (Job, jobs), (Vital, samples)]:
            for i in range(0, len(rows), 500):
                s.execute(insert(table).execution_options(render_nulls=True), rows[i : i + 500])


if __name__ == "__main__":
    seed()
