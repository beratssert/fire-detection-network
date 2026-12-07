import importlib
import sys
import types
from datetime import UTC, datetime, timedelta

import pytest
from gateway_logger.run_store import FRAMES_COLUMNS

from viewer.viewer.run_reader import RunData


class _Column:
    def __init__(self, streamlit):
        self.streamlit = streamlit

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def metric(self, label, value):
        self.streamlit.calls.append(("metric", label, value))

    def info(self, value):
        self.streamlit.calls.append(("info", value))

    def markdown(self, value, **_kwargs):
        self.streamlit.calls.append(("markdown", value))


class _Sidebar:
    def __init__(self, streamlit):
        self.streamlit = streamlit
        self.selected_option = None
        self.folder = ""
        self.replay = False
        self.restart = False

    def header(self, label):
        self.streamlit.calls.append(("sidebar_header", label))

    def selectbox(self, _label, options):
        return self.selected_option or options[0]

    def text_input(self, _label, placeholder=""):
        return self.folder

    def checkbox(self, _label):
        return self.replay

    def select_slider(self, _label, options, value):
        return value

    def button(self, _label):
        return self.restart


class _Streamlit(types.ModuleType):
    def __init__(self):
        super().__init__("streamlit")
        self.calls = []
        self.session_state = {}
        self.sidebar = _Sidebar(self)

    @staticmethod
    def fragment(**_kwargs):
        return lambda function: function

    def set_page_config(self, **_kwargs):
        return None

    def title(self, value):
        self.calls.append(("title", value))

    def caption(self, value):
        self.calls.append(("caption", value))

    def metric(self, label, value):
        self.calls.append(("metric", label, value))

    def columns(self, count):
        return [_Column(self) for _ in range(count)]

    def subheader(self, value):
        self.calls.append(("subheader", value))

    def error(self, value):
        self.calls.append(("error", value))

    def success(self, value):
        self.calls.append(("success", value))

    def info(self, value):
        self.calls.append(("info", value))

    def markdown(self, value, **_kwargs):
        self.calls.append(("markdown", value))

    def line_chart(self, value):
        self.calls.append(("line_chart", value.columns))

    def bar_chart(self, value):
        self.calls.append(("bar_chart", value))

    def json(self, value):
        self.calls.append(("json", value))

    def text(self, value):
        self.calls.append(("text", value))


class _FrameTable:
    def __init__(self, rows):
        self.rows = [dict(row) for row in rows]
        self._columns = []

    @property
    def columns(self):
        if self._columns:
            return self._columns
        return list(dict.fromkeys(f"Node {row['node_id']}" for row in self.rows if row.get("node_id")))

    @columns.setter
    def columns(self, columns):
        self._columns = columns

    @property
    def empty(self):
        return not self.rows

    def __contains__(self, column):
        return bool(self.rows) and column in self.rows[0]

    def __getitem__(self, columns):
        if isinstance(columns, list):
            return _FrameTable([{column: row.get(column) for column in columns} for row in self.rows])
        return [row.get(columns) for row in self.rows]

    def __setitem__(self, column, values):
        for row, value in zip(self.rows, values, strict=False):
            row[column] = value

    def dropna(self, *, subset):
        self.rows = [row for row in self.rows if all(row.get(column) not in (None, "") for column in subset)]
        return self

    def copy(self):
        return _FrameTable(self.rows)

    def set_index(self, _column):
        return self

    def pivot(self, *, columns, values):
        return self


class _Pandas(types.ModuleType):
    def __init__(self):
        super().__init__("pandas")
        self.DataFrame = _FrameTable
        self.to_numeric = lambda values, **_kwargs: values
        self.to_datetime = lambda values, **_kwargs: values


@pytest.fixture
def headless_app(monkeypatch):
    streamlit = _Streamlit()
    monkeypatch.setitem(sys.modules, "streamlit", streamlit)
    monkeypatch.setitem(sys.modules, "pandas", _Pandas())
    monkeypatch.delitem(sys.modules, "viewer.viewer.app", raising=False)
    module = importlib.import_module("viewer.viewer.app")
    return module, streamlit


def _sample_run():
    start = datetime(2026, 12, 7, tzinfo=UTC)
    first = {column: "" for column in FRAMES_COLUMNS}
    first.update(
        {
            "frame_id": "1",
            "run_id": "20261207T1800Z_lab_01",
            "node_id": "1",
            "rx_time": start.isoformat().replace("+00:00", "Z"),
            "epoch": "1",
            "counter": "10",
            "msg_type": "2",
            "alarm_flags": "2",
            "hop_count": "1",
            "temperature": "26.40",
            "humidity": "44.10",
            "gas_resistance": "102000",
            "battery_voltage": "3.300",
            "rssi": "-88.0",
            "snr": "6.10",
            "reject_reason": "",
        }
    )
    second = dict(first, frame_id="2", counter="12")
    third = dict(first, frame_id="3", node_id="2", counter="22", msg_type="1", alarm_flags="0")
    rejected = dict(first, frame_id="4", node_id="", reject_reason="bad_tag")
    metadata = {"run_id": first["run_id"], "end_utc": None, "topology": "2 -> 1 -> 0"}
    return RunData(
        metadata=metadata,
        frames=(first, second, third, rejected),
        serial_lines=tuple(f"line-{i}" for i in range(25)),
    )


def test_dashboard_renders_summary_alarm_topology_charts_and_rejections(headless_app, monkeypatch, tmp_path):
    app, streamlit = headless_app
    run = _sample_run()
    monkeypatch.setattr(app, "read_run", lambda _path: run)

    app.dashboard_fragment(tmp_path / "run", replay=False, replay_speed=1)

    metrics = [call for call in streamlit.calls if call[0] == "metric"]
    assert ("metric", "Run status", "LIVE") in metrics
    assert ("metric", "Accepted frames", 3) in metrics
    assert ("metric", "Rejected frames", 1) in metrics
    assert ("metric", "Estimated lost", 1) in metrics
    assert ("error", "ALARM — HUMIDITY") in streamlit.calls
    assert ("info", "NODE 2") in streamlit.calls
    assert ("info", "NODE 1") in streamlit.calls
    assert sum(call[0] == "line_chart" for call in streamlit.calls) == 5
    assert sum(call[0] == "bar_chart" for call in streamlit.calls) == 1
    assert ("text", "\n".join(f"line-{i}" for i in range(5, 25))) in streamlit.calls


def test_main_empty_state_and_demo_selection(headless_app, monkeypatch, tmp_path):
    app, streamlit = headless_app
    demo_dir = tmp_path / "demo_run"
    demo_dir.mkdir()
    for name in ("run.json", "frames.csv", "serial.log"):
        (demo_dir / name).write_text("", encoding="utf-8")
    monkeypatch.setattr(app, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(app, "DEMO_RUN_DIR", demo_dir)
    monkeypatch.setattr(app, "list_run_directories", lambda _path: [])
    selected_paths = []
    monkeypatch.setattr(app, "read_run", lambda path: selected_paths.append(path) or RunData({}, (), ()))

    app.main()

    assert selected_paths == [demo_dir]
    assert any(call[0] == "title" and call[1] == "Fire Detection — Live Run" for call in streamlit.calls)

    empty_app, empty_streamlit = headless_app
    monkeypatch.setattr(empty_app, "DEMO_RUN_DIR", tmp_path / "not-a-demo")
    empty_app.main()

    assert ("info", "No run folders found. Start the logger or choose a run folder.") in empty_streamlit.calls


def test_replay_cutoff_and_restart_button(headless_app, monkeypatch, tmp_path):
    app, streamlit = headless_app
    run = _sample_run()
    streamlit.sidebar.replay = True
    streamlit.sidebar.restart = True
    monkeypatch.setattr(app, "read_run", lambda _path: RunData(run.metadata, (), ()))
    monkeypatch.setattr(app, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(app, "DEMO_RUN_DIR", tmp_path / "missing-demo")
    monkeypatch.setattr(app, "list_run_directories", lambda _path: [tmp_path / "chosen-run"])

    app.main()

    assert "replay_anchor" in streamlit.session_state
    assert any(call[0] == "success" for call in streamlit.calls)

    start = datetime(2026, 12, 7, tzinfo=UTC)
    replay_run = RunData(
        metadata={},
        frames=tuple(
            {"frame_id": str(index), "rx_time": (start + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")}
            for index, seconds in enumerate((0, 2, 4), start=1)
        ),
        serial_lines=(),
    )
    streamlit.session_state["replay_anchor"] = 100.0
    monkeypatch.setattr(app.time, "monotonic", lambda: 102.5)

    assert [row["frame_id"] for row in app.replay_frames(replay_run, 1).frames] == ["1", "2"]
