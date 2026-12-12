"""Pure formatting and HTML rendering helpers for the Streamlit run viewer."""

from __future__ import annotations

import html
import math
from collections.abc import Iterable
from datetime import UTC, datetime

from .run_reader import Frame, Run
from .summarize import ALARM, DRY, NORMAL, NodeState, flag_names

SILENT_AFTER_S = 65 * 60
MISSING = "–"

_KNOWN_STATES = frozenset({NORMAL, DRY, ALARM})


def is_silent(state: NodeState) -> bool:
    """Return True when a node has not been heard for more than SILENT_AFTER_S."""
    return state.seconds_since > SILENT_AFTER_S


def ago(seconds: float) -> str:
    """Format an elapsed duration in seconds as a human-readable age string."""
    if not math.isfinite(seconds) or seconds <= 0:
        return "0 s ago"
    total = math.floor(seconds)
    if total < 60:
        return f"{total} s ago"
    minutes = total // 60
    if minutes < 60:
        return f"{minutes} min ago"
    hours, rem_minutes = divmod(minutes, 60)
    return f"{hours} h {rem_minutes} min ago"


def _fmt_temp(value: float | None) -> str:
    return MISSING if value is None else f"{value:.1f} °C"


def _fmt_humidity(value: float | None) -> str:
    return MISSING if value is None else f"{value:.1f} %"


def _fmt_gas(value: int | None) -> str:
    return MISSING if value is None else f"{value} Ω"


def _fmt_battery(value: float | None) -> str:
    return MISSING if value is None else f"{value:.2f} V"


def _fmt_rssi(value: float | None) -> str:
    return MISSING if value is None else f"{value:.1f} dBm"


def _flag_value(state: NodeState, name: str) -> str:
    if name == "temperature":
        return _fmt_temp(state.temperature)
    if name == "humidity":
        return _fmt_humidity(state.humidity)
    if name == "gas":
        return _fmt_gas(state.gas_resistance)
    return MISSING


def banner(states: Iterable[NodeState]) -> tuple[str, str]:
    """Return the top-level (level, text) banner summary for the current node states."""
    state_list = list(states)
    if not state_list:
        return NORMAL, "No frames yet"

    alarm_states = [s for s in state_list if s.state == ALARM]
    if alarm_states:
        parts: list[str] = []
        for s in alarm_states:
            names = flag_names(s.alarm_flags)
            if names:
                values = [_flag_value(s, name) for name in names]
                parts.append(f"node {s.node_id}: {', '.join(names)} ({', '.join(values)})")
            else:
                parts.append(f"node {s.node_id}")
        return ALARM, f"ALARM — {'; '.join(parts)}"

    dry_states = [s for s in state_list if s.state == DRY]
    if dry_states:
        nodes = ", ".join(f"node {s.node_id}" for s in dry_states)
        return DRY, f"Dry air — fire danger: {nodes}"

    return NORMAL, "All nodes normal"


def _card_class_and_label(state: NodeState) -> tuple[str, str]:
    if is_silent(state):
        return "silent", "Silent"
    if state.state == ALARM:
        return ALARM, "Alarm"
    if state.state == DRY:
        return DRY, "Dry air"
    return NORMAL, "Normal"


def node_card_html(state: NodeState) -> str:
    """Render one node status card as an HTML snippet."""
    css_class, state_label = _card_class_and_label(state)
    title = html.escape(f"Node {state.node_id}")
    badge = html.escape(state_label)
    age = html.escape(ago(state.seconds_since))

    rows = (
        ("Temperature", _fmt_temp(state.temperature)),
        ("Humidity", _fmt_humidity(state.humidity)),
        ("Gas", _fmt_gas(state.gas_resistance)),
        ("Battery", _fmt_battery(state.battery_voltage)),
        ("RSSI", _fmt_rssi(state.last_rssi)),
    )
    items_html = "".join(
        f'<div class="node-metric"><span class="node-label">{html.escape(label)}</span>'
        f'<span class="node-value">{html.escape(value)}</span></div>'
        for label, value in rows
    )

    return (
        f'<div class="node-card {html.escape(css_class, quote=True)}">'
        f'<div class="node-header">'
        f'<span class="node-title">{title}</span>'
        f'<span class="node-badge">{badge}</span>'
        f"</div>"
        f'<div class="node-age">{age}</div>'
        f'<div class="node-metrics">{items_html}</div>'
        f"</div>"
    )


def _topo_node_html(node_id: int, state_by_id: dict[int, NodeState]) -> str:
    title = html.escape(f"Node {node_id}")
    if node_id == 0:
        css_class = "gateway"
        sub = "gateway"
    elif node_id in state_by_id:
        node_state = state_by_id[node_id]
        if is_silent(node_state):
            css_class = "silent"
        elif node_state.state in _KNOWN_STATES:
            css_class = node_state.state
        else:
            css_class = "unknown"
        sub = _fmt_rssi(node_state.last_rssi)
    else:
        css_class = "unknown"
        sub = MISSING

    escaped_class = html.escape(css_class, quote=True)
    escaped_node = html.escape(str(node_id), quote=True)
    return (
        f'<span class="topo-node {escaped_class}" data-node="{escaped_node}">'
        f'<span class="topo-title">{title}</span>'
        f'<span class="topo-sub">{html.escape(sub)}</span>'
        f"</span>"
    )


def topology_html(routes: Iterable[Iterable[int]], states: Iterable[NodeState]) -> str:
    """Render parsed topology routes as HTML boxes linked by arrows."""
    route_list = [list(route) for route in routes if route]
    if not route_list:
        return ""

    state_by_id = {s.node_id: s for s in states}
    arrow = '<span class="topo-arrow" aria-hidden="true">→</span>'
    route_blocks = [
        '<div class="topo-route">' + arrow.join(_topo_node_html(node_id, state_by_id) for node_id in route) + "</div>"
        for route in route_list
    ]
    return '<div class="topo-map">' + "".join(route_blocks) + "</div>"


def run_status(run: Run, replaying: bool) -> str:
    """Return the current viewer status badge: REPLAY, FINISHED, or LIVE."""
    if replaying:
        return "REPLAY"
    if run.finished:
        return "FINISHED"
    return "LIVE"


def _utc_wall_time(timestamp: datetime) -> datetime:
    if timestamp.tzinfo is None:
        return timestamp
    return timestamp.astimezone(UTC).replace(tzinfo=None)


def chart_rows(frames: Iterable[Frame], field: str) -> list[dict[str, datetime | str | float]]:
    """Build long-format chart rows for one numeric frame field in received order."""
    rows: list[dict[str, datetime | str | float]] = []
    for frame in frames:
        if not frame.accepted or frame.node_id is None:
            continue
        value = getattr(frame, field)
        if value is None:
            continue
        rows.append(
            {
                "time": _utc_wall_time(frame.rx_time),
                "node": f"Node {frame.node_id}",
                "value": float(value),
            }
        )
    return rows
