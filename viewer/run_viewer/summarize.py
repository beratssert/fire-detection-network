"""Summarize decoded run frames for live and replay display."""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from .run_reader import Frame, Run, SerialLine, parse_utc

ALARM, DRY, NORMAL = "alarm", "dry", "normal"

_TEMPERATURE_FLAG = 1 << 0
_HUMIDITY_FLAG = 1 << 1
_GAS_FLAG = 1 << 2
_ALARM_FLAG_MASK = _TEMPERATURE_FLAG | _GAS_FLAG
_FLAG_BITS: tuple[tuple[int, str], ...] = (
    (_TEMPERATURE_FLAG, "temperature"),
    (_HUMIDITY_FLAG, "humidity"),
    (_GAS_FLAG, "gas"),
)
_TRUSTED_COUNTER_REASONS: frozenset[str | None] = frozenset({None, "msg_type"})


def flag_names(flags: int | None) -> list[str]:
    """Return active alarm flag names in bit order: temperature, humidity, gas."""
    if not flags:
        return []
    return [name for bit, name in _FLAG_BITS if flags & bit]


def parse_topology(text: object) -> list[list[int]]:
    """Parse a run.json topology string into routes of integer node IDs."""
    if not isinstance(text, str) or not text.strip():
        return []

    routes: list[list[int]] = []
    for raw_route in re.split(r"[,;]", text):
        raw_parts = raw_route.split("->")
        if len(raw_parts) < 2:
            return []
        route: list[int] = []
        for raw_part in raw_parts:
            part = raw_part.strip()
            if not part.isascii() or not part.isdigit():
                return []
            route.append(int(part))
        routes.append(route)
    return routes


@dataclass(frozen=True)
class NodeState:
    node_id: int
    state: str
    last_seen: datetime
    seconds_since: float
    last_rssi: float | None
    last_snr: float | None
    alarm_flags: int
    temperature: float | None
    humidity: float | None
    gas_resistance: int | None
    battery_voltage: float | None
    frames: int


def _classify_state(flags: int) -> str:
    if flags & _ALARM_FLAG_MASK:
        return ALARM
    if flags & _HUMIDITY_FLAG:
        return DRY
    return NORMAL


def node_states(frames: Iterable[Frame], now: datetime) -> list[NodeState]:
    """Compute the latest state of each node with an accepted frame, ordered by node_id.

    The state comes from the alarm flags of the node's last accepted frame, regardless of
    message type: temperature (bit 0) or gas (bit 2) gives ALARM; otherwise humidity (bit 1)
    gives DRY; otherwise NORMAL.
    """
    latest: dict[int, Frame] = {}
    counts: dict[int, int] = {}

    for frame in frames:
        if not frame.accepted or frame.node_id is None:
            continue
        node_id = frame.node_id
        latest[node_id] = frame
        counts[node_id] = counts.get(node_id, 0) + 1

    result: list[NodeState] = []
    for node_id in sorted(latest):
        last = latest[node_id]
        flags = last.alarm_flags if last.alarm_flags is not None else 0
        result.append(
            NodeState(
                node_id=node_id,
                state=_classify_state(flags),
                last_seen=last.rx_time,
                seconds_since=(now - last.rx_time).total_seconds(),
                last_rssi=last.rssi,
                last_snr=last.snr,
                alarm_flags=flags,
                temperature=last.temperature,
                humidity=last.humidity,
                gas_resistance=last.gas_resistance,
                battery_voltage=last.battery_voltage,
                frames=counts[node_id],
            )
        )
    return result


@dataclass(frozen=True)
class Quality:
    total: int
    accepted: int
    rejected: dict[str, int]
    lost: int
    lost_by_node: dict[int, int]
    restarts_by_node: dict[int, int]


def data_quality(frames: Iterable[Frame]) -> Quality:
    """Count accepted, rejected, lost frames and node restarts across a run's frames.

    Every rejected frame is counted in ``rejected`` by its reason. Lost frames and node
    restarts are estimated only from trusted counters — accepted frames and frames rejected
    for ``msg_type`` — ignoring counters from ``replay``, ``bad_tag``, or ``length`` rejections.
    """
    total = 0
    accepted = 0
    rejected: dict[str, int] = {}
    last_counter: dict[int, int] = {}
    lost_by_node: dict[int, int] = {}
    restarts_by_node: dict[int, int] = {}

    for frame in frames:
        total += 1
        if frame.reject_reason is None:
            accepted += 1
        else:
            rejected[frame.reject_reason] = rejected.get(frame.reject_reason, 0) + 1

        if frame.reject_reason not in _TRUSTED_COUNTER_REASONS:
            continue
        if frame.node_id is None or frame.counter is None:
            continue

        node_id = frame.node_id
        counter = frame.counter
        if node_id not in last_counter:
            last_counter[node_id] = counter
            lost_by_node[node_id] = 0
            restarts_by_node[node_id] = 0
            continue

        previous = last_counter[node_id]
        if counter > previous:
            lost_by_node[node_id] += counter - previous - 1
        elif counter < previous:
            restarts_by_node[node_id] += 1
            lost_by_node[node_id] += counter
        last_counter[node_id] = counter

    sorted_lost = dict(sorted(lost_by_node.items()))
    sorted_restarts = dict(sorted(restarts_by_node.items()))
    return Quality(
        total=total,
        accepted=accepted,
        rejected=rejected,
        lost=sum(sorted_lost.values()),
        lost_by_node=sorted_lost,
        restarts_by_node=sorted_restarts,
    )


def _replay_start(run: Run) -> datetime | None:
    raw_start = run.info.get("start_utc")
    if isinstance(raw_start, str):
        try:
            return parse_utc(raw_start)
        except ValueError:
            pass
    return run.frames[0].rx_time if run.frames else None


def replay(
    run: Run,
    elapsed_s: float,
    speed: float,
) -> tuple[tuple[Frame, ...], tuple[SerialLine, ...], datetime]:
    """Slice a run to the frames and serial lines received by start + elapsed_s * speed."""
    if not math.isfinite(speed) or speed <= 0:
        raise ValueError(f"speed must be positive, got {speed!r}")

    start = _replay_start(run)
    if start is None or (not run.frames and not run.serial):
        return (), (), start if start is not None else datetime.now(UTC)

    now = start + timedelta(seconds=elapsed_s * speed)
    shown_frames = tuple(frame for frame in run.frames if frame.rx_time <= now)
    shown_serial: list[SerialLine] = []
    for line in run.serial:
        if line.rx_time is not None and line.rx_time > now:
            break
        shown_serial.append(line)
    return shown_frames, tuple(shown_serial), now
