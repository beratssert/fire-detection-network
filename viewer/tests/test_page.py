from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from run_viewer.page import (
    SILENT_AFTER_S,
    ago,
    banner,
    chart_rows,
    is_silent,
    node_card_html,
    run_status,
    topology_html,
)
from run_viewer.run_reader import Frame, Run
from run_viewer.summarize import ALARM, DRY, NORMAL, NodeState

T0 = datetime(2026, 12, 5, 14, 30, 0, tzinfo=UTC)


def state(node_id, kind=NORMAL, flags=0, seconds_since=12.0, **values):
    return NodeState(
        node_id=node_id,
        state=kind,
        last_seen=T0,
        seconds_since=seconds_since,
        last_rssi=values.get("rssi", -87.5),
        last_snr=values.get("snr", 6.25),
        alarm_flags=flags,
        temperature=values.get("temperature", 27.4),
        humidity=values.get("humidity", 45.0),
        gas_resistance=values.get("gas", 100000),
        battery_voltage=values.get("battery", 3.3),
        frames=3,
    )


def test_silent_after_65_minutes():
    # one heartbeat per hour plus five minutes of margin
    assert SILENT_AFTER_S == 65 * 60
    assert is_silent(state(1, seconds_since=SILENT_AFTER_S)) is False
    assert is_silent(state(1, seconds_since=SILENT_AFTER_S + 1)) is True


def test_ago():
    assert ago(0) == "0 s ago"
    assert ago(12.4) == "12 s ago"
    assert ago(59.9) == "59 s ago"
    assert ago(60) == "1 min ago"
    assert ago(3599) == "59 min ago"
    assert ago(3600) == "1 h 0 min ago"
    assert ago(7500) == "2 h 5 min ago"
    assert ago(-3) == "0 s ago"  # clock differences never show a negative time


def test_banner_for_an_alarm_names_node_flags_and_values():
    states = [state(1), state(2, ALARM, flags=5, temperature=62.0, gas=12000)]

    level, text = banner(states)

    assert level == ALARM
    assert "ALARM" in text
    assert "node 2" in text
    assert "temperature" in text and "gas" in text
    assert "62.0 °C" in text
    assert "12000 Ω" in text
    assert "node 1" not in text


def test_banner_lists_every_node_in_alarm():
    level, text = banner([state(1, ALARM, flags=1), state(3, ALARM, flags=4)])

    assert level == ALARM
    assert "node 1" in text and "node 3" in text


def test_banner_for_dry_air_is_no_alarm():
    level, text = banner([state(1), state(2, DRY, flags=2, humidity=15.0)])

    assert level == DRY
    assert "ALARM" not in text
    assert "Dry air" in text
    assert "fire danger" in text
    assert "node 2" in text


def test_an_alarm_outranks_dry_air():
    level, _ = banner([state(1, DRY, flags=2), state(2, ALARM, flags=1)])

    assert level == ALARM


def test_banner_when_all_is_normal_or_empty():
    assert banner([state(1), state(2)]) == (NORMAL, "All nodes normal")
    assert banner([]) == (NORMAL, "No frames yet")


def test_node_card_shows_state_age_readings_and_rssi():
    html = node_card_html(state(2, ALARM, flags=5, seconds_since=3, temperature=62.0, humidity=18.0, rssi=-95.0))

    assert 'class="node-card alarm"' in html
    assert "Node 2" in html
    assert "3 s ago" in html
    assert "62.0 °C" in html
    assert "18.0 %" in html
    assert "-95.0 dBm" in html


def test_node_card_classes():
    assert 'class="node-card normal"' in node_card_html(state(1))
    assert 'class="node-card dry"' in node_card_html(state(1, DRY, flags=2))
    silent = node_card_html(state(1, seconds_since=SILENT_AFTER_S + 10))
    assert 'class="node-card silent"' in silent
    assert "silent" in silent.lower()


def test_node_card_with_missing_readings():
    html = node_card_html(state(1, temperature=None, humidity=None, gas=None, battery=None, rssi=None))

    assert "Node 1" in html
    assert "None" not in html
    assert "–" in html  # an en dash stands for a missing value


def test_topology_html_colours_nodes_by_state():
    html = topology_html([[2, 1, 0]], [state(1), state(2, ALARM, flags=1, rssi=-95.0)])

    assert html.count('class="topo-node') == 3
    assert 'class="topo-node alarm"' in html
    assert 'class="topo-node normal"' in html
    assert 'class="topo-node gateway"' in html
    assert "gateway" in html
    assert "-95.0 dBm" in html
    assert html.index('data-node="2"') < html.index('data-node="1"') < html.index('data-node="0"')


def test_topology_html_for_an_unknown_node_and_no_topology():
    html = topology_html([[5, 0]], [])

    assert 'class="topo-node unknown"' in html
    assert topology_html([], [state(1)]) == ""


def test_html_is_escaped():
    html = node_card_html(state(1, kind="<script>alert(1)</script>"))

    assert "<script>" not in html
    assert "&lt;script&gt;" in html or "script" not in html


def test_banner_for_an_alarm_without_flags_or_values():
    assert banner([state(1, ALARM, flags=0, temperature=None)]) == (ALARM, "ALARM — node 1")
    level, text = banner([state(1, ALARM, flags=1, temperature=None)])
    assert level == ALARM
    assert "None" not in text
    assert "–" in text


def test_a_silent_node_in_the_topology():
    html = topology_html([[1, 0]], [state(1, seconds_since=SILENT_AFTER_S + 10)])

    assert 'class="topo-node silent"' in html


def frame(frame_id, node_id, second, reject=None, **values):
    return Frame(
        frame_id=frame_id,
        node_id=node_id,
        rx_time=T0.replace(second=second),
        epoch=1,
        counter=frame_id,
        msg_type=1,
        alarm_flags=0,
        hop_count=1,
        temperature=values.get("temperature"),
        humidity=None,
        gas_resistance=values.get("gas"),
        battery_voltage=None,
        rssi=values.get("rssi"),
        snr=None,
        tag_ok=None,
        reject_reason=reject,
        raw_frame="00",
    )


def test_chart_rows_are_one_row_per_node_and_frame():
    # Long format (time, node, value): one line per node without gaps, one colour per node (review of the page).
    frames = [
        frame(1, 1, 1, temperature=27.4),
        frame(2, 2, 2, temperature=30.5),
        frame(3, 1, 3, temperature=None),  # no value: no row
        frame(4, 2, 4, temperature=99.0, reject="msg_type"),  # rejected: no row
        frame(5, 1, 5, temperature=28.0),
    ]

    rows = chart_rows(frames, "temperature")

    assert rows == [
        {"time": datetime(2026, 12, 5, 14, 30, 1), "node": "Node 1", "value": 27.4},
        {"time": datetime(2026, 12, 5, 14, 30, 2), "node": "Node 2", "value": 30.5},
        {"time": datetime(2026, 12, 5, 14, 30, 5), "node": "Node 1", "value": 28.0},
    ]
    assert all(row["time"].tzinfo is None for row in rows)  # UTC wall time, shown as such on the axis


def test_chart_rows_for_integer_fields_and_empty_input():
    rows = chart_rows([frame(1, 1, 1, gas=12000)], "gas_resistance")

    assert rows == [{"time": datetime(2026, 12, 5, 14, 30, 1), "node": "Node 1", "value": 12000.0}]
    assert chart_rows([], "rssi") == []


def test_run_status():
    finished = Run(Path("r"), "r", {}, (), (), True, ())
    live = Run(Path("r"), "r", {}, (), (), False, ())

    assert run_status(finished, replaying=False) == "FINISHED"
    assert run_status(live, replaying=False) == "LIVE"
    assert run_status(finished, replaying=True) == "REPLAY"


def test_chart_rows_convert_any_time_zone_to_utc_and_skip_frames_without_a_node():
    # suggestion S14
    plus_three = timezone(timedelta(hours=3))
    local = frame(1, 1, 1, temperature=27.4)
    local = local.__class__(**{**local.__dict__, "rx_time": datetime(2026, 12, 5, 17, 30, 1, tzinfo=plus_three)})
    no_node = frame(2, None, 2, temperature=30.0)

    rows = chart_rows([local, no_node], "temperature")

    assert rows == [{"time": datetime(2026, 12, 5, 14, 30, 1), "node": "Node 1", "value": 27.4}]
