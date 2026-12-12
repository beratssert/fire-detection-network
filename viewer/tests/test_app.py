"""Smoke tests of the Streamlit page. They need viewer/requirements.txt and are skipped without Streamlit (CI)."""

from pathlib import Path

import pytest

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest

VIEWER = Path(__file__).resolve().parents[1]
APP = VIEWER / "app.py"
DEMO_RUNS = VIEWER / "demo_runs"


def page_text(at):
    parts = [m.value for m in at.markdown] + [t.value for t in at.title] + [h.value for h in at.header]
    parts += [s.value for s in at.subheader] + [c.value for c in at.caption]
    return "\n".join(str(p) for p in parts)


def open_page(runs_dir=DEMO_RUNS):
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.run()
    at.text_input(key="runs_dir").set_value(str(runs_dir)).run()
    return at


def test_the_page_shows_the_demo_run():
    at = open_page()

    assert not at.exception
    text = page_text(at)
    assert "FINISHED" in text
    assert "node-card" in text
    assert "topo-node" in text
    assert "Dry air" in text  # node 2 ends the demo with dry air
    run_line = next(c.value for c in at.caption if str(c.value).startswith("Run "))
    assert "`" not in run_line  # plain text, no code box (suggestion S16)
    assert len(at.get("vega_lite_chart")) == 5  # temperature, humidity, gas, RSSI, SNR


def test_replay_mode():
    at = open_page()
    at.radio(key="mode").set_value("Replay").run()

    assert not at.exception
    assert "REPLAY" in page_text(at)


def test_an_empty_runs_folder(tmp_path):
    at = open_page(tmp_path)

    assert not at.exception
    assert "No runs" in page_text(at)
