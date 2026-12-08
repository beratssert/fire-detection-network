"""Tests of the Altair charts of the page; Altair comes with Streamlit, so they are skipped without it (CI)."""

import importlib
from datetime import datetime

import pytest

pytest.importorskip("altair")
charts = importlib.import_module("run_viewer.charts")
NODE_COLOURS, time_chart = charts.NODE_COLOURS, charts.time_chart

ROWS = [
    {"time": datetime(2026, 12, 5, 14, 30, 1), "node": "Node 1", "value": 27.4},
    {"time": datetime(2026, 12, 5, 14, 31, 1), "node": "Node 2", "value": 30.5},
]


def spec(rows=ROWS, unit="°C"):
    return time_chart(rows, unit).to_dict()


def test_time_axis_in_24_hour_utc():
    # The review of the page showed 14:31 UTC as "02:31": the axis must use 24-hour time.
    x = spec()["encoding"]["x"]
    assert x["field"] == "time"
    assert x["axis"]["format"] == "%H:%M"
    assert "UTC" in x["title"]
    assert x.get("scale", {}).get("type") == "utc" or x.get("timeUnit", "").startswith("utc")


def test_value_axis_titled_with_the_unit():
    y = spec(unit="dBm")["encoding"]["y"]
    assert y["field"] == "value"
    assert y["title"] == "dBm"


def test_one_distinct_colour_per_node():
    colour = spec()["encoding"]["color"]
    assert colour["field"] == "node"
    assert colour["scale"]["range"] == list(NODE_COLOURS)
    assert len(set(NODE_COLOURS)) == len(NODE_COLOURS) >= 6


def test_points_on_the_lines():
    # Heartbeats are far apart, so every frame is drawn as a point on its line.
    mark = spec()["mark"]
    assert mark["type"] == "line"
    assert mark.get("point") in (True, {"filled": True}) or isinstance(mark.get("point"), dict)


def test_times_carry_an_explicit_utc_offset():
    # Vega-Lite reads a time without an offset in the browser's time zone (UTC+3 here); suggestion S17.
    values = next(iter(spec()["datasets"].values()))
    assert [v["time"] for v in values] == ["2026-12-05T14:30:01+00:00", "2026-12-05T14:31:01+00:00"]


def test_a_chart_without_rows():
    assert next(iter(spec(rows=[])["datasets"].values())) == []
