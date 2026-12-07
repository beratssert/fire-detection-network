"""Streamlit dashboard for live and replayed gateway runs."""

# ruff: noqa: E402, I001

from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path

# Permit ``streamlit run viewer/viewer/app.py`` from the repository root.
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

import streamlit as st  # noqa: E402

from viewer.viewer.run_reader import list_run_directories, read_run  # noqa: E402
from viewer.viewer.summarize import (  # noqa: E402
    accepted_frames,
    active_alarm_names,
    alarm_states,
    estimate_lost_frames,
    latest_state,
    reject_counts,
    topology_nodes,
)


RUNS_DIR = REPOSITORY_ROOT / "data" / "runs"
DEMO_RUN_DIR = REPOSITORY_ROOT / "viewer" / "demo_run"
REFRESH_SECONDS = 2


def parse_rx_time(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def replay_frames(run, replay_speed: float) -> type:
    if not replay_speed:
        return run
    start = parse_rx_time(run.frames[0].get("rx_time", "")) if run.frames else None
    end = parse_rx_time(run.frames[-1].get("rx_time", "")) if run.frames else None
    if start is None or end is None:
        return run

    anchor = st.session_state.setdefault("replay_anchor", time.monotonic())
    elapsed = (time.monotonic() - anchor) * replay_speed
    cutoff = start.timestamp() + elapsed
    if cutoff > end.timestamp():
        cutoff = end.timestamp()
    replayed = tuple(
        frame
        for frame in run.frames
        if (parsed := parse_rx_time(frame.get("rx_time", ""))) is not None and parsed.timestamp() <= cutoff
    )
    from dataclasses import replace

    return replace(run, frames=replayed)


@st.fragment(run_every=REFRESH_SECONDS)
def dashboard_fragment(run_dir: Path, replay: bool, replay_speed: float) -> None:
    run = read_run(run_dir)
    if replay:
        from dataclasses import replace

        frames = replay_frames(run, replay_speed).frames
        run = replace(run, frames=frames)

    frames = accepted_frames(run)
    latest = latest_state(run)
    rejected = reject_counts(run)

    st.title("Fire Detection — Live Run")
    st.caption(f"{run_dir.name} · refreshes every {REFRESH_SECONDS} seconds · raw files are read only")

    status = "LIVE" if run.metadata.get("end_utc") is None else "FINISHED"
    st.metric("Run status", status)

    columns = st.columns(4)
    columns[0].metric("Accepted frames", len(frames))
    columns[1].metric("Rejected frames", sum(rejected.values()))
    columns[2].metric("Active nodes", len(latest))
    columns[3].metric("Estimated lost", estimate_lost_frames(run))

    active_names = active_alarm_names(run)
    if active_names:
        st.error("ALARM — " + ", ".join(name.upper() for name in active_names))
    else:
        st.success("NO ACTIVE ALARM")

    topology = topology_nodes(run.metadata.get("topology", ""))
    if topology:
        st.subheader("Network path")
        layout = st.columns(len(topology) * 2 - 1)
        for index, node_id in enumerate(topology):
            with layout[index * 2]:
                st.info(f"NODE {node_id}")
            if index < len(topology) - 1:
                with layout[index * 2 + 1]:
                    st.markdown("<div style='text-align:center;font-size:2rem;'>→</div>", unsafe_allow_html=True)

    if latest:
        st.subheader("Node status")
        node_columns = st.columns(min(len(latest), 5))

        states = alarm_states(run)
        for column, node_id in zip(node_columns, sorted(states), strict=False):
            state = states[node_id]
            if state["status"] == "alarm":
                badge = "ALARM: " + ", ".join(state["flags"])
            else:
                badge = "HEARTBEAT / OK"
            column.metric(f"Node {node_id}", badge)

    if frames:
        import pandas as pd

        frame_table = pd.DataFrame(frames)
        for column in (
            "node_id",
            "epoch",
            "counter",
            "msg_type",
            "alarm_flags",
            "hop_count",
            "temperature",
            "humidity",
            "gas_resistance",
            "battery_voltage",
            "rssi",
            "snr",
        ):
            if column in frame_table:
                frame_table[column] = pd.to_numeric(frame_table[column], errors="coerce")
        if "rx_time" in frame_table:
            frame_table["rx_time"] = pd.to_datetime(frame_table["rx_time"], errors="coerce", utc=True)

        st.subheader("Readings over time")
        for title, column_name, unit in (
            ("Temperature", "temperature", "°C"),
            ("Humidity", "humidity", "%RH"),
            ("Gas resistance", "gas_resistance", "Ω"),
            ("RSSI", "rssi", "dBm"),
            ("SNR", "snr", "dB"),
        ):
            if column_name not in frame_table:
                continue
            chart = frame_table.dropna(subset=["rx_time", column_name]).copy()
            if chart.empty:
                continue
            chart = chart.set_index("rx_time")[["node_id", column_name]].pivot(columns="node_id", values=column_name)
            chart.columns = [f"Node {node_id}" for node_id in chart.columns]
            st.line_chart(chart)
            st.caption(f"{title} ({unit})")

    if rejected:
        st.subheader("Rejected frames")
        st.bar_chart(rejected)

    st.subheader("Run details")
    st.json(run.metadata)

    st.subheader("Serial log")
    st.text("\n".join(run.serial_lines[-20:]) if run.serial_lines else "No serial lines yet.")


def main() -> None:
    st.set_page_config(page_title="Fire Detection Run Viewer", layout="wide")

    st.sidebar.header("Run selection")
    runs = list_run_directories(RUNS_DIR)
    demo_run_exists = all((DEMO_RUN_DIR / name).is_file() for name in ("run.json", "frames.csv", "serial.log"))
    demo_option = "Demo run"
    choices = ([demo_option] if demo_run_exists else []) + [path.name for path in runs]
    if choices:
        selected_name = st.sidebar.selectbox("Recorded run", choices)
        if selected_name == demo_option:
            run_dir = DEMO_RUN_DIR
        else:
            run_dir = RUNS_DIR / selected_name
    else:
        run_dir = None

    manual = st.sidebar.text_input("Run folder (optional)", placeholder="/absolute/path/to/run")
    if manual:
        candidate = Path(manual).expanduser().resolve()
        if candidate.is_dir():
            run_dir = candidate

    st.sidebar.header("Replay")
    replay = st.sidebar.checkbox("Replay recorded run")
    replay_speed = st.sidebar.select_slider("Replay speed", options=[1, 2, 5, 10], value=1)

    if replay:
        if st.sidebar.button("Restart replay"):
            st.session_state["replay_anchor"] = time.monotonic()

    if run_dir is None:
        st.info("No run folders found. Start the logger or choose a run folder.")
        return

    dashboard_fragment(run_dir, replay, float(replay_speed))


if __name__ == "__main__":
    main()
