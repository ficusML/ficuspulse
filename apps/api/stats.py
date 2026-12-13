import os
from collections import defaultdict

from sqlalchemy import func, select

from packages.core.db import (
    Agent,
    Board,
    Delivery,
    Incident,
    Job,
    Monitor,
    Route,
    Site,
    Slot,
    Vital,
    now,
)
from packages.core.rules import durations, percentile


def fields(obj, keys):
    return {k: getattr(obj, k) for k in keys.split()}


def snapshot(s):
    if os.getenv("FICUSPULSE_DEMO") == "1":
        return (s.scalar(select(func.max(Slot.ts))) or now() - 300) + 300
    return now()


def stats(s, hours, region=""):
    end = snapshot(s)
    start = end - hours * 3600
    slots = defaultdict(list)
    query = (
        select(Slot)
        .where(Slot.ts + Slot.seconds > start, Slot.ts <= end, Slot.complete)
        .order_by(Slot.ts)
    )
    if region:
        for r, j in s.execute(
            query.add_columns(Job).join(Job, Job.slot == Slot.id).where(Job.region == region)
        ):
            data = j.result or {}
            r.state = {True: "up", False: "down", None: "unknown"}[data.get("ok")]
            r.ms = data.get("ms") if data.get("ok") else None
            r.reason = data.get("reason")
            s.expunge(r)
            slots[r.mid].append(r)
    else:
        for r in s.scalars(query):
            slots[r.mid].append(r)
    monitors = []
    for m in s.scalars(select(Monitor).where(Monitor.archived == False).order_by(Monitor.id)):
        if region and region not in m.settings["regions"] and not slots[m.id]:
            continue
        a = [r for r in slots[m.id] if r.ts + r.seconds > start]
        for i, r in enumerate(a[:-1]):
            if r.ts + r.seconds > a[i + 1].ts:
                if r in s:
                    s.expunge(r)
                r.seconds = a[i + 1].ts - r.ts
        data = fields(m, "id name url active settings created due")
        data.update(durations(a, max(m.created, start), end))
        points = [r.ms for r in a if r.ms is not None]
        last = a[-1] if a else None
        data.update(
            state=(last.state if last and end - last.ts <= max(2 * last.seconds, 30) else "unknown")
            if m.active
            else "paused",
            p50=percentile(points, 0.5),
            p95=percentile(points, 0.95),
            p99=percentile(points, 0.99),
            count=len(a),
            last=last.ts if last else None,
            series=[[r.ts, r.ms, r.state, r.seconds, r.anomalous, r.reason] for r in a],
        )
        monitors.append(data)
    return dict(
        monitors=monitors,
        now=end,
        start=start,
        agents=[
            fields(a, "id name lat lng seen") for a in s.scalars(select(Agent).order_by(Agent.id))
        ],
        boards=[
            fields(a, "id name widgets version")
            for a in s.scalars(select(Board).order_by(Board.id))
        ],
        incidents=[
            fields(a, "id mid kind opened closed detail history")
            for a in s.scalars(select(Incident).order_by(Incident.id.desc()).limit(200))
        ],
        notifications=[
            fields(a, "id channel status body error attempts")
            for a in s.scalars(select(Delivery).order_by(Delivery.id.desc()).limit(200))
        ],
    )


def traffic(s, hours):
    sites = [
        fields(site, "id origin token sitemap error last_sync") for site in s.scalars(select(Site))
    ]
    groups = defaultdict(lambda: defaultdict(list))
    for v in s.scalars(select(Vital).where(Vital.ts >= snapshot(s) - hours * 3600)):
        groups[v.route][v.path, v.device, v.metric].append(v.value)
    routes = []
    for r in s.scalars(select(Route).order_by(Route.id.desc())):
        row = fields(r, "id site path mode sources")
        metrics = defaultdict(list)
        for (path, dev, key), values in groups[r.id].items():
            metrics[path, dev, key] += values
            if r.path != path:
                metrics[r.path, dev, key] += values
        row["metrics"] = [
            dict(path=p, device=d, metric=k, count=len(v), p75=percentile(v, 0.75))
            for (p, d, k), v in metrics.items()
        ]
        routes.append(row)
    return dict(sites=sites, routes=routes)


def vital_history(s, route_id, path, hours, metric):
    route = s.get(Route, route_id)
    if not route or route.mode not in ["public", "private"]:
        return []
    end = snapshot(s)
    start = end - hours * 3600
    count = 30 if hours == 720 else 24 if hours == 24 else 28 if hours == 168 else 12
    size = (end - start) // count
    query = select(Vital.ts, Vital.device, Vital.value).where(
        Vital.route == route_id, Vital.ts >= start, Vital.ts <= end, Vital.metric == metric
    )
    if path != route.path:
        query = query.where(Vital.path == path)
    bins = defaultdict(list)
    for ts, device, value in s.execute(query):
        bins[min(count - 1, (ts - start) // size), device].append(value)
    return [
        dict(
            ts=start + i * size,
            mobile=percentile(bins[i, "mobile"], 0.75),
            desktop=percentile(bins[i, "desktop"], 0.75),
        )
        for i in range(count)
    ]
