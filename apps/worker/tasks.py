"""Only the scheduler advances intervals. An agent never directly updates an incident."""

from statistics import median

from sqlalchemy import select

from packages.core.db import Delivery, Incident, Job, Monitor, Slot, now, read
from packages.core.rules import advance, boundary, verdict


def schedule(s, t):
    for m in s.scalars(
        select(Monitor).where(Monitor.active, Monitor.due <= t).with_for_update(skip_locked=True)
    ):
        cfg = m.settings
        # Missed intervals remain gaps. Never run catch-up checks for past observations.
        ts = t
        m.due = t + cfg["interval"]
        slot = Slot(mid=m.id, ts=ts, seconds=cfg["interval"], policy=cfg)
        s.add(slot)
        s.flush()
        for region in cfg["regions"]:
            s.add(
                Job(
                    slot=slot.id,
                    region=region,
                    deadline=ts + cfg["interval"],
                    payload={
                        "url": m.url,
                        "selector": cfg.get("selector", ""),
                        "timeout": cfg["timeout"],
                    },
                )
            )
    s.flush()


def take(s, region, mode="both", limit=4):
    t = now()
    stmt = select(Job).where(
        Job.region == region, Job.lease <= t, Job.deadline > t, Job.result == None
    )
    if mode == "http":
        stmt = stmt.where(Job.payload["selector"].as_string() == "")
    if mode == "browser":
        stmt = stmt.where(Job.payload["selector"].as_string() != "")
    jobs = list(
        s.scalars(stmt.order_by(Job.deadline).limit(limit).with_for_update(skip_locked=True))
    )
    for j in jobs:
        j.lease = t + j.payload["timeout"] + 3
    return [{"id": j.id, "payload": j.payload} for j in jobs]


def accept(s, region, id, result):
    j = s.get(Job, id, with_for_update=True)
    if not j or j.region != region:
        return False
    if j.result is not None:
        return True
    if j.deadline < now():
        return False
    j.result = {**result, "received": now()}
    return True


def notify(s, incident, m, event, t):
    s.flush()
    msg = {
        "event_id": f"{incident.id}-{event}",
        "monitor": m.name,
        "incident": incident.id,
        "type": incident.kind,
        "event": event,
        "time": t,
        "detail": incident.detail,
    }
    for channel in ["inbox", *read(s, "channels", {}).keys()]:
        s.add(
            Delivery(
                channel=channel,
                incident=incident.id,
                event=event,
                body=msg,
                due=t,
                status="sent" if channel == "inbox" else "queued",
            )
        )


def process(s, slot, m, jobs):
    cfg = slot.policy
    results = [j.result or {} for j in jobs]
    status = verdict([r.get("ok") for r in results], cfg)
    slot.state = m.state = status
    slot.complete = True
    ms = [r["ms"] for r in results if r.get("ok") and r.get("ms") != None]
    slot.ms = median(ms) if ms else None
    slot.reason = ", ".join(
        f"{j.region}: "
        + ((j.result or {}).get("reason") or (j.result or {}).get("error") or "No result")
        for j in jobs
        if not (j.result or {}).get("ok")
    )
    tracks = dict(m.streaks or {})
    conditions = {
        "Availability": (
            None if status == "unknown" else status == "down",
            slot.reason or status,
            1,
        )
    }
    if slot.ms is not None and status in ("up", "partial"):
        hist = tracks.get("baseline", [])
        limit = boundary(hist) if cfg["anomaly"] else None
        slot.anomalous = limit is not None and slot.ms > limit
        slow = slot.anomalous or slot.ms > cfg["threshold"]
        if not slot.anomalous and not tracks.get("Latency", {}).get("active"):
            tracks["baseline"] = (hist + [slot.ms])[-60:]
        conditions["Latency"] = (
            slow,
            f"{slot.ms:.0f} ms"
            + (
                f" · baseline limit {limit:.0f} ms"
                if slot.anomalous
                else f" · limit {cfg['threshold']} ms"
            ),
            cfg["confirm"],
        )
    else:
        conditions["Latency"] = (None, "No successful sample", cfg["confirm"])
    expiries = [r["tls_expiry"] for r in results if r.get("tls_expiry")]
    if expiries:
        days = (min(expiries) - slot.ts) // 86400
        conditions["Certificate"] = (days <= cfg.get("cert_days", 7), f"{days} days to expiry", 1)
    else:
        conditions["Certificate"] = (None, "No TLS data", 1)
    for kind, (signal, detail, count) in conditions.items():
        tracks[kind], event = advance(tracks.get(kind), signal, count, cfg["recovery"])
        if not event:
            continue
        if event == "opened":
            inc = Incident(
                mid=m.id,
                kind=kind,
                opened=slot.ts,
                detail=detail,
                history=[{"time": slot.ts, "detail": detail}],
            )
            s.add(inc)
        else:
            inc = s.scalar(
                select(Incident).where(
                    Incident.mid == m.id, Incident.kind == kind, Incident.closed == None
                )
            )
            if not inc:
                continue
            inc.closed = slot.ts
            inc.history = inc.history + [{"time": slot.ts, "detail": "Recovered"}]
        notify(s, inc, m, event, slot.ts)
    m.streaks = tracks


def finish(s, t):
    blocked = set()
    for slot in s.scalars(
        select(Slot)
        .where(Slot.complete == False)
        .order_by(Slot.ts)
        .with_for_update(skip_locked=True)
    ):
        if slot.mid in blocked:
            continue
        jobs = list(s.scalars(select(Job).where(Job.slot == slot.id)))
        if any(j.result is None and j.deadline > t for j in jobs):
            blocked.add(slot.mid)
            continue
        m = s.get(Monitor, slot.mid)
        if m and m.active:
            process(s, slot, m, jobs)
        else:
            slot.complete = True
