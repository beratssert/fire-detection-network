"""Streamlit live and replay viewer for frame-logger runs.

Start from the repository root:
    streamlit run viewer/app.py --theme.base light
"""

from __future__ import annotations

import html
import time
from datetime import UTC, datetime
from pathlib import Path

import streamlit as st
from run_viewer.charts import time_chart
from run_viewer.page import banner, chart_rows, node_card_html, run_status, topology_html
from run_viewer.run_reader import Frame, Run, SerialLine, list_runs, parse_utc, read_run
from run_viewer.summarize import data_quality, node_states, parse_topology, replay

VIEWER_DIR = Path(__file__).resolve().parent
REPO_ROOT = VIEWER_DIR.parent
DATA_RUNS_DIR = REPO_ROOT / "data" / "runs"
DEMO_RUNS_DIR = VIEWER_DIR / "demo_runs"

_REPLAY_SPEEDS: dict[str, float] = {
    "1×": 1.0,
    "10×": 10.0,
    "60×": 60.0,
}

_SERIAL_LOG_LIMIT = 200

_CSS = """
<style>
.status-banner {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
    padding: 1.25rem 1.5rem;
    border-radius: 12px;
    border: 2px solid transparent;
    background: #f5f5f5;
    color: #263238;
    margin-bottom: 1.25rem;
}
.status-banner.normal {
    background: #e8f5e9;
    border-color: #2e7d32;
    color: #1b3b1e;
}
.status-banner.dry {
    background: #fff8e1;
    border-color: #d97706;
    color: #5c3d00;
}
.status-banner.alarm {
    background: #b71c1c;
    border-color: #7f0000;
    color: #ffffff;
}
.banner-text {
    font-size: 1.65rem;
    font-weight: 700;
    line-height: 1.3;
    color: inherit;
}
.banner-badge {
    font-size: 1rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    padding: 0.35rem 0.85rem;
    border-radius: 999px;
    background: rgba(0, 0, 0, 0.12);
    color: inherit;
    white-space: nowrap;
}
.status-banner.alarm .banner-badge {
    background: rgba(255, 255, 255, 0.22);
    color: #ffffff;
}
.node-card {
    padding: 1.15rem 1.25rem;
    border-radius: 12px;
    border: 2px solid #cfd8dc;
    background: #f5f5f5;
    color: #263238;
    margin-bottom: 0.75rem;
}
.node-card.normal {
    background: #f1f8f2;
    border-color: #2e7d32;
    color: #1b3b1e;
}
.node-card.dry {
    background: #fffbeb;
    border-color: #d97706;
    color: #5c3d00;
}
.node-card.alarm {
    background: #ffebee;
    border-color: #c62828;
    color: #7f1d1d;
}
.node-card.silent {
    background: #eceff1;
    border-color: #607d8b;
    color: #263238;
}
.node-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    margin-bottom: 0.2rem;
}
.node-title {
    font-size: 1.35rem;
    font-weight: 700;
    color: inherit;
}
.node-badge {
    font-size: 0.9rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    padding: 0.2rem 0.6rem;
    border-radius: 999px;
    background: rgba(0, 0, 0, 0.08);
    color: inherit;
}
.node-age {
    font-size: 1rem;
    color: inherit;
    opacity: 0.85;
    margin-bottom: 0.85rem;
}
.node-metrics {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0.5rem 1rem;
}
.node-metric {
    display: flex;
    flex-direction: column;
}
.node-label {
    font-size: 0.85rem;
    color: inherit;
    opacity: 0.85;
}
.node-value {
    font-size: 1.15rem;
    font-weight: 600;
    color: inherit;
    font-variant-numeric: tabular-nums;
}
.topo-map {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    margin: 0.5rem 0 1.25rem 0;
}
.topo-route {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.75rem;
}
.topo-node {
    display: inline-flex;
    flex-direction: column;
    align-items: center;
    min-width: 7.5rem;
    padding: 0.65rem 1rem;
    border-radius: 10px;
    border: 2px solid #90a4ae;
    background: #f5f5f5;
    color: #263238;
    text-align: center;
}
.topo-node.normal {
    background: #e8f5e9;
    border-color: #2e7d32;
    color: #1b3b1e;
}
.topo-node.dry {
    background: #fff8e1;
    border-color: #d97706;
    color: #5c3d00;
}
.topo-node.alarm {
    background: #ffebee;
    border-color: #c62828;
    color: #7f1d1d;
}
.topo-node.silent {
    background: #eceff1;
    border-color: #607d8b;
    color: #263238;
}
.topo-node.gateway {
    background: #e3f2fd;
    border-color: #1565c0;
    color: #0d3c61;
}
.topo-node.unknown {
    background: #f5f5f5;
    border-color: #757575;
    border-style: dashed;
    color: #263238;
}
.topo-title {
    font-size: 1.1rem;
    font-weight: 700;
    color: inherit;
}
.topo-sub {
    font-size: 0.9rem;
    color: inherit;
    opacity: 0.85;
    font-variant-numeric: tabular-nums;
}
.topo-arrow {
    font-size: 1.5rem;
    font-weight: 700;
    color: var(--text-color, #455a64);
    opacity: 0.8;
}
</style>
"""


def _default_runs_dir() -> str:
    if list_runs(DATA_RUNS_DIR):
        return str(DATA_RUNS_DIR)
    return str(DEMO_RUNS_DIR)


def _live_now(run: Run) -> datetime:
    if run.finished:
        raw_end = run.info.get("end_utc")
        if isinstance(raw_end, str):
            try:
                return parse_utc(raw_end)
            except ValueError:
                pass
        if run.frames:
            return run.frames[-1].rx_time
    return datetime.now(UTC)


def _banner_html(level: str, text: str, status: str) -> str:
    safe_level = html.escape(level, quote=True)
    safe_text = html.escape(text)
    safe_status = html.escape(status)
    return (
        f'<div class="status-banner {safe_level}">'
        f'<span class="banner-text">{safe_text}</span>'
        f'<span class="banner-badge">{safe_status}</span>'
        f"</div>"
    )


def _format_serial_line(line: SerialLine) -> str:
    if line.rx_time is None:
        return line.text
    milliseconds = line.rx_time.microsecond // 1000
    return f"{line.rx_time:%Y-%m-%dT%H:%M:%S}.{milliseconds:03d}Z {line.text}"


def _render_chart_row(
    frames: tuple[Frame, ...],
    specs: tuple[tuple[str, str, str], ...],
    empty_message: str,
) -> None:
    cols = st.columns(len(specs))
    for col, (label, attr, unit) in zip(cols, specs, strict=True):
        with col:
            st.caption(label)
            rows = chart_rows(frames, attr)
            if not rows:
                st.caption(empty_message)
            else:
                st.altair_chart(time_chart(rows, unit), use_container_width=True)


def _render_charts(frames: tuple[Frame, ...]) -> None:
    st.subheader("Sensor readings")
    _render_chart_row(
        frames,
        (
            ("Temperature", "temperature", "°C"),
            ("Humidity", "humidity", "%RH"),
            ("Gas resistance", "gas_resistance", "Ω"),
        ),
        "No accepted readings yet.",
    )

    st.subheader("Radio link")
    _render_chart_row(
        frames,
        (
            ("RSSI", "rssi", "dBm"),
            ("SNR", "snr", "dB"),
        ),
        "No accepted frames yet.",
    )


def _render_quality(frames: tuple[Frame, ...]) -> None:
    st.subheader("Data quality")
    quality = data_quality(frames)
    total_rejected = sum(quality.rejected.values())
    total_restarts = sum(quality.restarts_by_node.values())

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Frames", quality.total)
    c2.metric("Accepted", quality.accepted)
    c3.metric("Rejected", total_rejected)
    c4.metric("Estimated lost", quality.lost)
    c5.metric("Restarts", total_restarts)

    if quality.rejected:
        breakdown = ", ".join(f"{reason}: {count}" for reason, count in sorted(quality.rejected.items()))
        st.caption(f"Rejected by reason — {breakdown}")

    lost_details = [f"Node {node_id}: {count}" for node_id, count in quality.lost_by_node.items() if count > 0]
    restart_details = [f"Node {node_id}: {count}" for node_id, count in quality.restarts_by_node.items() if count > 0]
    detail_parts: list[str] = []
    if lost_details:
        detail_parts.append(f"Lost by node — {', '.join(lost_details)}")
    if restart_details:
        detail_parts.append(f"Restarts by node — {', '.join(restart_details)}")
    if detail_parts:
        st.caption(" | ".join(detail_parts))


def _render_run(run: Run, *, replaying: bool, speed: float) -> None:
    if replaying:
        started_at = st.session_state.get("replay_started_at", time.monotonic())
        offset_s = st.session_state.get("replay_offset_s", 0.0)
        elapsed_s = offset_s / speed + max(0.0, time.monotonic() - started_at)
        shown_frames, shown_serial, now = replay(run, elapsed_s=elapsed_s, speed=speed)
    else:
        shown_frames = run.frames
        shown_serial = run.serial
        now = _live_now(run)

    states = node_states(shown_frames, now)
    level, banner_text = banner(states)
    status = run_status(run, replaying=replaying)

    st.markdown(_banner_html(level, banner_text, status), unsafe_allow_html=True)

    st.caption(f"Run {run.run_id} — view time {now:%Y-%m-%d %H:%M:%S} UTC")

    if states:
        cols = st.columns(len(states))
        for col, node_state in zip(cols, states, strict=True):
            with col:
                st.markdown(node_card_html(node_state), unsafe_allow_html=True)
    else:
        st.markdown("Waiting for the first accepted frame.")

    routes = parse_topology(run.info.get("topology"))
    topo_markup = topology_html(routes, states)
    if topo_markup:
        st.subheader("Network path")
        st.markdown(topo_markup, unsafe_allow_html=True)

    _render_charts(shown_frames)
    _render_quality(shown_frames)

    with st.expander("Run details"):
        if run.info:
            st.json(run.info)
        else:
            st.caption("No run metadata available.")

    with st.expander("Serial log"):
        recent = shown_serial[-_SERIAL_LOG_LIMIT:]
        if recent:
            st.code("\n".join(_format_serial_line(line) for line in recent), language=None)
        else:
            st.caption("No serial lines yet.")

    with st.expander("Warnings"):
        if run.warnings:
            for warning in run.warnings:
                st.markdown(f"- {warning}")
        else:
            st.caption("No warnings.")


@st.fragment(run_every=2)
def _render_live_fragment(run_dir: Path) -> None:
    _render_run(read_run(run_dir), replaying=False, speed=1.0)


@st.fragment(run_every=1)
def _render_replay_fragment(run_dir: Path, speed: float) -> None:
    _render_run(read_run(run_dir), replaying=True, speed=speed)


def main() -> None:
    st.set_page_config(page_title="LoRa Fire Detection — Run Viewer", layout="wide")
    st.markdown(_CSS, unsafe_allow_html=True)

    st.sidebar.title("Run viewer")
    default_dir = _default_runs_dir()
    runs_dir_text = st.sidebar.text_input("Runs folder", value=default_dir, key="runs_dir")
    runs_dir = Path(runs_dir_text.strip()) if runs_dir_text.strip() else Path(default_dir)
    runs = list_runs(runs_dir)

    if not runs:
        st.title("LoRa Fire Detection — Run Viewer")
        st.markdown(f"No runs found in `{runs_dir}`.")
        return

    selected_run = st.sidebar.selectbox("Run", options=runs, format_func=lambda p: p.name, key="selected_run")
    mode = st.sidebar.radio("Mode", options=["Live", "Replay"], key="mode")
    replaying = mode == "Replay"
    speed_label = st.sidebar.selectbox(
        "Replay speed",
        options=list(_REPLAY_SPEEDS),
        disabled=not replaying,
        key="replay_speed",
    )
    speed = _REPLAY_SPEEDS[speed_label]
    restart_clicked = st.sidebar.button("Restart replay", disabled=not replaying)

    run_key = str(selected_run)
    now_mono = time.monotonic()
    if replaying:
        switched_on = not st.session_state.get("replay_active", False)
        changed_run = st.session_state.get("replay_run") != run_key
        if switched_on or changed_run or restart_clicked or "replay_started_at" not in st.session_state:
            st.session_state["replay_started_at"] = now_mono
            st.session_state["replay_offset_s"] = 0.0
            st.session_state["replay_speed_value"] = speed
        elif st.session_state.get("replay_speed_value", speed) != speed:
            prev_speed = st.session_state["replay_speed_value"]
            st.session_state["replay_offset_s"] = (
                st.session_state.get("replay_offset_s", 0.0)
                + max(0.0, now_mono - st.session_state["replay_started_at"]) * prev_speed
            )
            st.session_state["replay_started_at"] = now_mono
            st.session_state["replay_speed_value"] = speed
        st.session_state["replay_active"] = True
        st.session_state["replay_run"] = run_key
    else:
        st.session_state["replay_active"] = False
        st.session_state["replay_run"] = run_key

    if replaying:
        _render_replay_fragment(selected_run, speed)
    else:
        run = read_run(selected_run)
        if run.finished:
            _render_run(run, replaying=False, speed=1.0)
        else:
            _render_live_fragment(selected_run)


main()
