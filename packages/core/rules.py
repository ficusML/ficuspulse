import math
from statistics import median


def verdict(results, policy):
    n = len(results)
    k = {"any": 1, "majority": n // 2 + 1, "all": n, "count": policy.get("count", 1)}[
        policy["rule"]
    ]
    failures = sum(r is False for r in results)
    missing = results.count(None)
    if failures >= k:
        return "down"
    if failures + missing >= k:
        return "unknown"
    return "partial" if failures else "up"


def boundary(values):
    if len(values) < 30:
        return None
    med = median(values)
    return med + max(100, 5.2 * median(abs(v - med) for v in values))


def percentile(values, q):
    return sorted(values)[math.ceil(len(values) * q) - 1] if values else None


def advance(track, signal, opening, recovery):
    """A gap breaks the streak, never resolves a known incident."""
    state = dict(track or {})
    state["bad"] = state.get("bad", 0) + 1 if signal is True else 0
    state["good"] = state.get("good", 0) + 1 if signal is False else 0
    event = None
    if not state.get("active") and state["bad"] >= opening:
        event = "opened"
        state["active"] = True
    elif state.get("active") and state["good"] >= recovery:
        event = "resolved"
        state["active"] = False
    return state, event


def durations(rows, start, end):
    covered = down = 0
    for r in rows:
        duration = max(0, min(r.ts + r.seconds, end) - max(start, r.ts))
        if r.state in ("up", "partial", "down"):
            covered += duration
        if r.state == "down":
            down += duration
    return {
        "uptime": round(100 * (covered - down) / covered, 3) if covered else None,
        "coverage": round(100 * covered / (end - start), 3) if end > start else 0,
        "down_seconds": down,
    }
