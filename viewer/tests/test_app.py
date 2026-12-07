# ruff: noqa: E402

import csv
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("streamlit.testing.v1")

from gateway_logger.run_store import FRAMES_COLUMNS
from streamlit.testing.v1 import AppTest

from viewer.viewer import app as viewer_app
from viewer.viewer.run_reader import RunData

APP_PATH = Path(__file__).resolve().parents[1] / "viewer" / "app.py"
DEMO_RUN_DIR = Path(__file__).resolve().parents[1] / "demo_run"


def test_demo_dashboard_renders_finished_run_and_readings():
    app = AppTest.from_file(str(APP_PATH)).run()

    assert not app.exception
    assert app.title[0].value == "Fire Detection — Live Run"
    assert [(metric.label, metric.value) for metric in app.metric[:5]] == [
        ("Run status", "FINISHED"),
        ("Accepted frames", "4"),
        ("Rejected frames", "1"),
        ("Active nodes", "2"),
        ("Estimated lost", "2"),
    ]
    assert app.success[0].value == "NO ACTIVE ALARM"
    assert len(app.get("vega_lite_chart")) == 6


def test_manual_run_shows_live_alarm_state(tmp_path):
    run_dir = tmp_path / "live-run"
    run_dir.mkdir()
    metadata = json.loads((DEMO_RUN_DIR / "run.json").read_text(encoding="utf-8"))
    metadata["end_utc"] = None
    metadata["topology"] = ""
    (run_dir / "run.json").write_text(json.dumps(metadata), encoding="utf-8")

    with (DEMO_RUN_DIR / "frames.csv").open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    rows = [row for row in rows if not row["reject_reason"]]
    rows[-1]["alarm_flags"] = "2"
    with (run_dir / "frames.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FRAMES_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (run_dir / "serial.log").write_bytes((DEMO_RUN_DIR / "serial.log").read_bytes())

    app = AppTest.from_file(str(APP_PATH)).run()
    app.text_input[0].set_value(str(run_dir)).run()

    assert not app.exception
    assert next(metric.value for metric in app.metric if metric.label == "Run status") == "LIVE"
    assert app.error[0].value == "ALARM — HUMIDITY"
    assert any(metric.label == "Node 2" and metric.value == "ALARM: humidity" for metric in app.metric)


def test_replay_frames_uses_rx_time_cutoff_and_caps_at_run_end(monkeypatch):
    start = datetime(2026, 12, 7, tzinfo=UTC)
    frames = tuple(
        {"frame_id": str(index), "rx_time": (start + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")}
        for index, seconds in enumerate((0, 2, 4), start=1)
    )
    run = RunData(metadata={}, frames=frames, serial_lines=())
    monkeypatch.setattr(viewer_app, "st", SimpleNamespace(session_state={"replay_anchor": 100.0}))
    monkeypatch.setattr(viewer_app.time, "monotonic", lambda: 102.5)

    replayed = viewer_app.replay_frames(run, replay_speed=1)
    completed = viewer_app.replay_frames(run, replay_speed=10)

    assert [frame["frame_id"] for frame in replayed.frames] == ["1", "2"]
    assert [frame["frame_id"] for frame in completed.frames] == ["1", "2", "3"]
    assert viewer_app.replay_frames(run, replay_speed=0) is run


def test_replay_frames_leaves_run_unchanged_when_timestamps_are_invalid(monkeypatch):
    run = RunData(metadata={}, frames=({"rx_time": "bad"},), serial_lines=())
    monkeypatch.setattr(viewer_app, "st", SimpleNamespace(session_state={}))

    assert viewer_app.replay_frames(run, replay_speed=1) is run
    assert viewer_app.parse_rx_time("2026-12-07T18:00:00Z") == datetime(2026, 12, 7, 18, tzinfo=UTC)
    assert viewer_app.parse_rx_time("not-a-timestamp") is None


def test_replay_controls_can_start_and_restart_demo():
    app = AppTest.from_file(str(APP_PATH)).run()

    app.checkbox[0].check().run()
    assert app.checkbox[0].value is True
    assert [button.label for button in app.button] == ["Restart replay"]

    app.button[0].click().run()

    assert not app.exception


def test_empty_run_selection_shows_guidance(monkeypatch, tmp_path):
    messages = []

    class SidebarStub:
        @staticmethod
        def header(_label):
            return None

        @staticmethod
        def text_input(_label, placeholder=""):
            return ""

        @staticmethod
        def checkbox(_label):
            return False

        @staticmethod
        def select_slider(_label, options, value):
            return value

        @staticmethod
        def button(_label):
            return False

    streamlit_stub = SimpleNamespace(
        sidebar=SidebarStub(),
        set_page_config=lambda **_kwargs: None,
        info=messages.append,
    )
    monkeypatch.setattr(viewer_app, "st", streamlit_stub)
    monkeypatch.setattr(viewer_app, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(viewer_app, "DEMO_RUN_DIR", tmp_path / "demo_run")
    monkeypatch.setattr(viewer_app, "list_run_directories", lambda _path: [])

    viewer_app.main()

    assert messages == ["No run folders found. Start the logger or choose a run folder."]


def test_run_with_unavailable_sensor_values_renders_without_charts(tmp_path):
    run_dir = tmp_path / "sparse-run"
    run_dir.mkdir()
    metadata = json.loads((DEMO_RUN_DIR / "run.json").read_text(encoding="utf-8"))
    metadata["end_utc"] = None
    metadata["topology"] = ""
    (run_dir / "run.json").write_text(json.dumps(metadata), encoding="utf-8")

    with (DEMO_RUN_DIR / "frames.csv").open(encoding="utf-8", newline="") as source:
        row = next(csv.DictReader(source))
    for field in ("temperature", "humidity", "gas_resistance", "battery_voltage", "rssi", "snr"):
        row[field] = ""
    with (run_dir / "frames.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FRAMES_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerow(row)
    (run_dir / "serial.log").write_bytes(b"")

    app = AppTest.from_file(str(APP_PATH)).run()
    app.text_input[0].set_value(str(run_dir)).run()

    assert not app.exception
    assert next(metric.value for metric in app.metric if metric.label == "Run status") == "LIVE"
    assert len(app.get("vega_lite_chart")) == 0
