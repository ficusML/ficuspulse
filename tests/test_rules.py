from types import SimpleNamespace

import pytest

from packages.core.rules import advance, boundary, durations, percentile, verdict


@pytest.mark.parametrize(
    "rule,votes,status",
    [
        ("majority", [True, False, None], "unknown"),
        ("majority", [False, False, True], "down"),
        ("majority", [True, True, None], "up"),
        ("majority", [False, True], "partial"),
        ("any", [False, True], "down"),
        ("any", [None, True], "unknown"),
        ("all", [False, False, None], "unknown"),
        ("all", [True, False], "partial"),
        ("count", [True, False, False], "down"),
        ("majority", [False], "down"),
    ],
)
def test_verdict(rule, votes, status):
    assert verdict(votes, dict(rule=rule, count=2)) == status


def test_gaps():
    def row(t, n, state):
        return SimpleNamespace(ts=t, seconds=n, state=state)

    rows = [row(0, 3000, "up"), row(3000, 300, "down"), row(3300, 300, "unknown")]
    assert durations(rows, 0, 3600) == dict(uptime=90.909, coverage=91.667, down_seconds=300)
    assert durations(rows, 3300, 3600)["uptime"] is None
    assert durations(rows, 3300, 3600)["coverage"] == 0
    assert durations(rows, 2990, 3010)["uptime"] == 50


def test_anomaly():
    assert boundary([200] * 29) is None
    assert boundary([200] * 60) == 300
    assert percentile([200, 100, 900], 0.95) == 900


@pytest.mark.parametrize("recover", [1, 2, 3, 5])
def test_streak(recover):
    state = {}
    events = []
    for signal in [True, False, True, True, True, True, None] + [False] * recover:
        state, event = advance(state, signal, 3, recover)
        if event:
            events.append(event)
    assert events == ["opened", "resolved"] and event == "resolved"


def test_interrupted_recovery():
    state = {}
    for val in [True, False, True, False, None, False, False]:
        state, event = advance(state, val, 1, 3)
    assert event is None and state["active"]
