import json
from datetime import timedelta
from pathlib import Path

import make_demo_run
import pytest
from gateway_logger.frame_codec import evaluate_frame
from run_viewer.run_reader import read_run
from run_viewer.summarize import ALARM, DRY, data_quality, node_states, parse_topology

DEMO_RUNS = Path(__file__).resolve().parents[1] / "demo_runs"
# Default M1 thresholds of firmware/lib/sensors/sensors.h (firmware/README.md).
TEMP_ALARM_ABOVE_C = 55.0
HUMIDITY_DRY_BELOW_PCT = 20.0
GAS_ALARM_BELOW_OHM = 20000


def demo_dir():
    runs = sorted(p for p in DEMO_RUNS.iterdir() if p.is_dir())
    assert len(runs) == 1
    return runs[0]


def expected_flags(frame):
    flags = 0
    if frame.temperature is not None and frame.temperature > TEMP_ALARM_ABOVE_C:
        flags |= 1
    if frame.humidity is not None and frame.humidity < HUMIDITY_DRY_BELOW_PCT:
        flags |= 2
    if frame.gas_resistance is not None and frame.gas_resistance < GAS_ALARM_BELOW_OHM:
        flags |= 4
    return flags


def test_the_committed_demo_run_is_what_the_script_writes(tmp_path):
    written = make_demo_run.write_demo_run(tmp_path)

    committed = demo_dir()
    assert written.name == committed.name
    for name in ("frames.csv", "serial.log"):
        assert (written / name).read_bytes() == (committed / name).read_bytes(), name
    # The logger writes run.json in text mode, so its line ends differ on Windows; compare the content.
    written_json = json.loads((written / "run.json").read_text(encoding="utf-8"))
    assert written_json == json.loads((committed / "run.json").read_text(encoding="utf-8"))


def test_the_demo_run_reads_without_warnings():
    run = read_run(demo_dir())

    assert run.warnings == ()
    assert run.finished is True
    assert "demo" in (run.info.get("notes") or "").lower()
    duration = run.frames[-1].rx_time - run.frames[0].rx_time
    assert timedelta(minutes=20) <= duration <= timedelta(minutes=40)
    assert {f.node_id for f in run.frames if f.accepted} == {1, 2}
    routes = parse_topology(run.info.get("topology"))
    assert routes and {1, 2} <= {n for route in routes for n in route}


def test_flags_match_the_readings_and_the_thresholds():
    # Review of #37: an alarm must not say "temperature" while the chart shows 28 °C.
    for frame in read_run(demo_dir()).frames:
        if frame.accepted:
            assert frame.alarm_flags == expected_flags(frame), frame.frame_id
            if frame.msg_type == 2:
                assert frame.alarm_flags & (1 | 4), frame.frame_id


def test_raw_frames_and_serial_log_encode_the_same_values():
    run = read_run(demo_dir())
    frame_lines = [s.text for s in run.serial if s.text.startswith("F,")]
    assert [line.rsplit(",", 1)[1] for line in frame_lines] == [f.raw_frame for f in run.frames]
    for frame in run.frames:
        decoded, reason = evaluate_frame(bytes.fromhex(frame.raw_frame), "none")
        assert (reason or None) == frame.reject_reason
        if frame.accepted:
            assert decoded.counter == frame.counter
            assert decoded.temperature_c == pytest.approx(frame.temperature)
            assert decoded.gas_resistance_ohm == frame.gas_resistance


def test_the_demo_shows_every_case():
    run = read_run(demo_dir())
    q = data_quality(run.frames)

    assert q.lost >= 1
    assert sum(q.restarts_by_node.values()) >= 1
    assert q.rejected.get("msg_type", 0) >= 1
    assert q.rejected.get("length", 0) >= 1

    seen = set()
    start = run.frames[0].rx_time
    for minute in range(0, 41):
        now = start + timedelta(minutes=minute)
        shown = [f for f in run.frames if f.rx_time <= now]
        seen |= {s.state for s in node_states(shown, now)}
    assert {ALARM, DRY} <= seen


def test_the_demo_has_a_heartbeat_during_the_alarm_that_keeps_the_alarm():
    # Review of #41: when an alarm and a heartbeat are due together the node sends the alarm first, then the heartbeat
    # with the same flags (#36); the page must stay red.
    run = read_run(demo_dir())
    frames = list(run.frames)
    found = False
    for i, f in enumerate(frames):
        if f.accepted and f.node_id == 1 and f.msg_type == 1 and f.alarm_flags & (1 | 4):
            previous = [p for p in frames[:i] if p.accepted and p.node_id == 1][-1]
            assert previous.msg_type == 2
            assert previous.alarm_flags == f.alarm_flags
            assert (previous.temperature, previous.gas_resistance) == (f.temperature, f.gas_resistance)
            assert f.rx_time - previous.rx_time <= timedelta(seconds=1)  # sent right after the alarm (suggestion S20)
            shown = frames[: i + 1]
            states = {s.node_id: s.state for s in node_states(shown, f.rx_time)}
            assert states[1] == ALARM
            found = True
    assert found
