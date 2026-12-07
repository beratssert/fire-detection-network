"""Summaries for live and replayed run data."""

from __future__ import annotations

from collections import Counter

from .run_reader import RunData


def accepted_frames(run: RunData) -> tuple[dict[str, str], ...]:
    return tuple(frame for frame in run.frames if not frame.get("reject_reason", "").strip())


def reject_counts(run: RunData) -> dict[str, int]:
    counts = Counter()
    for frame in run.frames:
        reason = frame.get("reject_reason", "").strip()
        if reason:
            counts[reason] += 1
    return dict(sorted(counts.items()))


def latest_state(run: RunData) -> dict[str, dict[str, str]]:
    latest: dict[str, dict[str, str]] = {}
    for frame in accepted_frames(run):
        node_id = frame.get("node_id", "").strip()
        if node_id:
            latest[node_id] = frame
    return latest


def topology_nodes(topology: str) -> list[str]:
    if not isinstance(topology, str):
        return []
    return [node.strip() for node in topology.split("->") if node.strip()]


def alarm_flags(value: str) -> list[str]:
    try:
        flags = int(value)
    except (TypeError, ValueError):
        return []
    names = ("temperature", "humidity", "gas")
    return [name for bit, name in enumerate(names) if flags & (1 << bit)]


def estimate_lost_frames(run: RunData) -> int:
    previous: dict[tuple[str, str], int] = {}
    lost = 0
    for frame in accepted_frames(run):
        node_id = frame.get("node_id", "").strip()
        epoch = frame.get("epoch", "").strip()
        counter_text = frame.get("counter", "").strip()
        if not node_id or not epoch or not counter_text:
            continue
        try:
            counter = int(counter_text)
        except ValueError:
            continue
        key = (node_id, epoch)
        if key in previous:
            gap = counter - previous[key] - 1
            if gap > 0:
                lost += gap
        previous[key] = counter
    return lost


def alarm_states(run: RunData) -> dict[str, dict[str, object]]:
    states: dict[str, dict[str, object]] = {}
    for node_id, frame in latest_state(run).items():
        names = tuple(alarm_flags(frame.get("alarm_flags", "")))
        states[node_id] = {
            "status": "alarm" if names else "ok",
            "flags": names,
        }
    return states


def active_alarm_names(run: RunData) -> tuple[str, ...]:
    names: set[str] = set()
    for state in alarm_states(run).values():
        names.update(state["flags"])
    return tuple(name for name in ("temperature", "humidity", "gas") if name in names)
