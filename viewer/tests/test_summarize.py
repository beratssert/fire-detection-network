from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from run_viewer.run_reader import Frame, Run, SerialLine
from run_viewer.summarize import (
    ALARM,
    DRY,
    NORMAL,
    data_quality,
    flag_names,
    node_states,
    parse_topology,
    replay,
)

T0 = datetime(2026, 12, 5, 14, 30, 0, tzinfo=UTC)


def frame(frame_id, node_id=1, second=0, counter=None, msg_type=1, flags=0, reject=None, epoch=1, **values):
    """A frame received `second` seconds after T0; a length rejection has no decoded fields."""
    decoded = reject != "length"
    return Frame(
        frame_id=frame_id,
        node_id=node_id if decoded else None,
        rx_time=T0 + timedelta(seconds=second),
        epoch=epoch if decoded else None,
        counter=(frame_id if counter is None else counter) if decoded else None,
        msg_type=msg_type if decoded else None,
        alarm_flags=flags if decoded else None,
        hop_count=1 if decoded else None,
        temperature=values.get("temperature", 27.4) if decoded else None,
        humidity=values.get("humidity", 45.0) if decoded else None,
        gas_resistance=values.get("gas", 100000) if decoded else None,
        battery_voltage=values.get("battery", 3.3) if decoded else None,
        rssi=values.get("rssi", -87.5),
        snr=values.get("snr", 6.25),
        tag_ok=None,
        reject_reason=reject,
        raw_frame="00",
    )


def run_of(frames, serial=(), start=T0, finished=True):
    info = {"start_utc": start.strftime("%Y-%m-%dT%H:%M:%SZ")} if start is not None else {}
    return Run(Path("r"), "r", info, tuple(frames), tuple(serial), finished, ())


# --- flags and topology ---


def test_flag_names():
    assert flag_names(0) == []
    assert flag_names(None) == []
    assert flag_names(1) == ["temperature"]
    assert flag_names(2) == ["humidity"]
    assert flag_names(4) == ["gas"]
    assert flag_names(7) == ["temperature", "humidity", "gas"]


def test_parse_topology():
    assert parse_topology("2 -> 1 -> 0") == [[2, 1, 0]]
    assert parse_topology("1->0") == [[1, 0]]
    assert parse_topology("2 -> 1 -> 0, 3 -> 1 -> 0") == [[2, 1, 0], [3, 1, 0]]
    assert parse_topology("2 -> 1 -> 0; 3 -> 0") == [[2, 1, 0], [3, 0]]
    for bad in (None, "", "two -> one", "2 -> -> 0", 42):
        assert parse_topology(bad) == []


# --- state of the nodes ---


def test_node_state_from_its_last_accepted_frame():
    frames = [
        frame(1, node_id=1, second=0),
        frame(2, node_id=2, second=10, rssi=-95.0),
        frame(3, node_id=1, second=60, msg_type=2, flags=1, temperature=62.0),
    ]
    states = node_states(frames, now=T0 + timedelta(seconds=72))

    assert [s.node_id for s in states] == [1, 2]
    one, two = states
    assert one.state == ALARM
    assert one.alarm_flags == 1
    assert one.temperature == pytest.approx(62.0)
    assert one.last_seen == T0 + timedelta(seconds=60)
    assert one.seconds_since == pytest.approx(12.0)
    assert one.frames == 2
    assert two.state == NORMAL
    assert two.last_rssi == pytest.approx(-95.0)
    assert two.seconds_since == pytest.approx(62.0)


def test_low_humidity_alone_is_dry_air_not_an_alarm():
    # Decided in #18: a heartbeat with only the humidity flag is fire danger, not a fire.
    states = node_states([frame(1, msg_type=1, flags=2, humidity=15.0)], now=T0)

    assert states[0].state == DRY


def test_an_alarm_with_dry_air_is_an_alarm():
    states = node_states([frame(1, msg_type=2, flags=1 | 2)], now=T0)

    assert states[0].state == ALARM
    assert states[0].alarm_flags == 3


def test_an_alarm_ends_with_the_next_heartbeat():
    frames = [frame(1, second=0, msg_type=2, flags=4), frame(2, second=60, msg_type=1, flags=0)]

    assert node_states(frames, now=T0)[0].state == NORMAL


def test_a_heartbeat_during_an_alarm_keeps_the_alarm():
    # Review of #41: the node of #36 sends the alarm and then the heartbeat with the same flags when both are due,
    # so the state comes from the flags of the last accepted frame, not from its message type.
    frames = [
        frame(1, second=0, msg_type=2, flags=1, temperature=62.0),
        frame(2, second=1, msg_type=1, flags=1, temperature=62.0),
    ]
    states = node_states(frames, now=T0 + timedelta(seconds=2))

    assert states[0].state == ALARM
    assert states[0].alarm_flags == 1


def test_state_from_the_flags_of_the_last_frame():
    assert node_states([frame(1, msg_type=1, flags=4)], now=T0)[0].state == ALARM  # gas
    assert node_states([frame(1, msg_type=1, flags=2 | 4)], now=T0)[0].state == ALARM  # gas and dry air
    assert node_states([frame(1, msg_type=2, flags=2)], now=T0)[0].state == DRY  # humidity alone is no alarm
    assert node_states([frame(1, msg_type=2, flags=0)], now=T0)[0].state == NORMAL


def test_rejected_frames_do_not_change_the_state():
    frames = [
        frame(1, second=0),
        frame(2, second=10, msg_type=2, flags=1, reject="bad_tag"),
        frame(3, second=20, reject="length"),
    ]
    states = node_states(frames, now=T0 + timedelta(seconds=30))

    assert len(states) == 1
    assert states[0].state == NORMAL
    assert states[0].last_seen == T0
    assert states[0].frames == 1


def test_no_frames_no_nodes():
    assert node_states([], now=T0) == []


# --- data quality ---


def test_counts_frames_and_rejections():
    frames = [
        frame(1),
        frame(2, reject="msg_type"),
        frame(3, reject="length"),
        frame(4, reject="length"),
        frame(5),
    ]
    q = data_quality(frames)

    assert q.total == 5
    assert q.accepted == 2
    assert q.rejected == {"msg_type": 1, "length": 2}


def test_lost_frames_from_counter_gaps():
    frames = [frame(1, counter=5), frame(2, counter=6), frame(3, counter=9), frame(4, counter=10)]
    q = data_quality(frames)

    assert q.lost == 2  # 7 and 8
    assert q.lost_by_node == {1: 2}
    assert q.restarts_by_node == {1: 0}


def test_a_rejected_frame_with_a_counter_is_not_lost():
    # Review of #37: the frame arrived, it was only rejected for its message type.
    frames = [frame(1, counter=1), frame(2, counter=2, reject="msg_type"), frame(3, counter=3)]

    assert data_quality(frames).lost == 0


def test_counters_of_replay_and_bad_tag_frames_are_not_used():
    # Review of #41 (M3): a replayed frame carries an old counter, and the counter of a frame with a bad tag cannot be
    # trusted; only accepted frames and frames rejected for msg_type count.
    frames = [
        frame(1, counter=10),
        frame(2, counter=1, reject="replay"),
        frame(3, counter=500, reject="bad_tag"),
        frame(4, counter=11),
    ]
    q = data_quality(frames)

    assert q.lost == 0
    assert q.restarts_by_node == {1: 0}
    assert q.rejected == {"replay": 1, "bad_tag": 1}


def test_a_length_rejection_has_no_counter():
    frames = [frame(1, counter=1), frame(2, reject="length"), frame(3, counter=3)]

    assert data_quality(frames).lost == 1


def test_a_restart_is_not_lost_frames():
    # In M1 the counter starts again at 0 after a restart (D15, frame-format.md).
    frames = [frame(1, counter=40), frame(2, counter=41), frame(3, counter=0), frame(4, counter=1)]
    q = data_quality(frames)

    assert q.lost == 0
    assert q.restarts_by_node == {1: 1}


def test_frames_lost_right_after_a_restart_are_counted():
    frames = [frame(1, counter=40), frame(2, counter=2), frame(3, counter=3)]
    q = data_quality(frames)

    assert q.lost == 2  # 0 and 1 after the restart
    assert q.restarts_by_node == {1: 1}


def test_the_first_counter_of_a_node_is_not_a_gap():
    # The node was running before the logger started.
    assert data_quality([frame(1, counter=500), frame(2, counter=501)]).lost == 0


def test_a_repeated_counter_is_no_gap_and_no_restart():
    q = data_quality([frame(1, counter=5), frame(2, counter=5), frame(3, counter=6)])

    assert q.lost == 0
    assert q.restarts_by_node == {1: 0}


def test_lost_frames_per_node():
    frames = [
        frame(1, node_id=1, counter=1),
        frame(2, node_id=2, counter=10),
        frame(3, node_id=1, counter=4),
        frame(4, node_id=2, counter=11),
    ]
    q = data_quality(frames)

    assert q.lost_by_node == {1: 2, 2: 0}
    assert q.lost == 2


def test_empty_run_quality():
    q = data_quality([])

    assert (q.total, q.accepted, q.lost) == (0, 0, 0)
    assert q.rejected == {}
    assert q.lost_by_node == {}


# --- replay ---


def test_replay_shows_what_had_arrived_at_that_time():
    frames = [frame(1, second=1), frame(2, second=61), frame(3, second=121)]
    serial = [
        SerialLine(T0 + timedelta(seconds=1), "F,1"),
        SerialLine(None, "garbage"),
        SerialLine(T0 + timedelta(seconds=61), "F,2"),
        SerialLine(T0 + timedelta(seconds=121), "F,3"),
    ]
    run = run_of(frames, serial)

    shown_frames, shown_serial, now = replay(run, elapsed_s=30.0, speed=2.0)

    assert now == T0 + timedelta(seconds=60)
    assert [f.frame_id for f in shown_frames] == [1]
    assert [s.text for s in shown_serial] == ["F,1", "garbage"]  # a line without a time follows its predecessor


def test_replay_at_the_end_shows_everything():
    frames = [frame(1, second=1), frame(2, second=61)]
    run = run_of(frames, [SerialLine(T0 + timedelta(seconds=61), "F,2")])

    shown_frames, shown_serial, now = replay(run, elapsed_s=1000.0, speed=1.0)

    assert len(shown_frames) == 2
    assert len(shown_serial) == 1
    assert now == T0 + timedelta(seconds=1000)


def test_replay_starts_at_the_first_frame_without_a_start_time():
    run = run_of([frame(1, second=50), frame(2, second=70)], start=None)

    shown_frames, _, now = replay(run, elapsed_s=10.0, speed=1.0)

    assert now == T0 + timedelta(seconds=60)
    assert [f.frame_id for f in shown_frames] == [1]


def test_replay_of_an_empty_run():
    shown_frames, shown_serial, _ = replay(run_of([], start=None), elapsed_s=5.0, speed=1.0)

    assert shown_frames == ()
    assert shown_serial == ()


def test_replay_rejects_a_bad_speed():
    with pytest.raises(ValueError):
        replay(run_of([frame(1)]), elapsed_s=1.0, speed=0.0)


# --- edge cases (suggestion S9) ---


@pytest.mark.parametrize("text", ["2", "1 -> 0,", "1 -> 0;;2 -> 0", "1 -> 0 -> "])
def test_a_topology_with_an_incomplete_route_is_not_drawn(text):
    assert parse_topology(text) == []


def test_spaces_in_the_topology_do_not_matter():
    assert parse_topology(" 2 ->1-> 0 ") == [[2, 1, 0]]


def test_only_length_rejections_give_no_counters():
    q = data_quality([frame(1, reject="length"), frame(2, reject="length")])

    assert (q.total, q.accepted, q.lost) == (2, 0, 0)
    assert q.rejected == {"length": 2}
    assert q.lost_by_node == {}
    assert q.restarts_by_node == {}


def test_replay_with_an_invalid_start_time_starts_at_the_first_frame():
    run = Run(Path("r"), "r", {"start_utc": "not a time"}, (frame(1, second=50),), (), True, ())

    _, _, now = replay(run, elapsed_s=10.0, speed=1.0)

    assert now == T0 + timedelta(seconds=60)


def test_replay_of_an_empty_run_with_a_start_time():
    shown_frames, shown_serial, now = replay(run_of([]), elapsed_s=10.0, speed=1.0)

    assert (shown_frames, shown_serial) == ((), ())
    assert now == T0


@pytest.mark.parametrize("speed", [-1.0, float("nan"), float("inf")])
def test_replay_rejects_a_negative_or_non_finite_speed(speed):
    with pytest.raises(ValueError):
        replay(run_of([frame(1)]), elapsed_s=1.0, speed=speed)


def test_a_node_with_only_untrusted_counters_has_no_entry():
    # suggestion S18: a forged node ID must not appear in the lost-frame counts
    q = data_quality([frame(1, node_id=1, counter=5), frame(2, node_id=9, counter=7, reject="bad_tag")])

    assert q.lost_by_node == {1: 0}
    assert q.restarts_by_node == {1: 0}
