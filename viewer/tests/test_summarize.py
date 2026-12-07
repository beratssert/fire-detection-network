from viewer.viewer.run_reader import RunData
from viewer.viewer.summarize import (
    accepted_frames,
    active_alarm_names,
    alarm_flags,
    alarm_states,
    estimate_lost_frames,
    latest_state,
    reject_counts,
    topology_nodes,
)


def test_rejected_frames_are_excluded_from_readings_and_counted():
    run = RunData(
        metadata={},
        frames=(
            {"node_id": "1", "epoch": "1", "counter": "10", "reject_reason": ""},
            {"node_id": "1", "epoch": "1", "counter": "11", "reject_reason": "bad_tag"},
        ),
        serial_lines=(),
    )

    assert len(accepted_frames(run)) == 1
    assert reject_counts(run) == {"bad_tag": 1}


def test_latest_state_is_per_node():
    run = RunData(
        metadata={},
        frames=(
            {"node_id": "1", "counter": "1", "reject_reason": ""},
            {"node_id": "2", "counter": "4", "reject_reason": ""},
            {"node_id": "1", "counter": "2", "reject_reason": ""},
        ),
        serial_lines=(),
    )

    assert latest_state(run)["1"]["counter"] == "2"
    assert latest_state(run)["2"]["counter"] == "4"


def test_alarm_flags_and_lost_frame_estimate():
    run = RunData(
        metadata={},
        frames=(
            {"node_id": "1", "epoch": "1", "counter": "10", "alarm_flags": "5", "reject_reason": ""},
            {"node_id": "1", "epoch": "1", "counter": "13", "alarm_flags": "5", "reject_reason": ""},
            {"node_id": "1", "epoch": "1", "counter": "14", "alarm_flags": "5", "reject_reason": "bad_tag"},
        ),
        serial_lines=(),
    )

    assert alarm_flags("5") == ["temperature", "gas"]
    assert estimate_lost_frames(run) == 2


def test_topology_nodes():
    assert topology_nodes("2 -> 1 -> 0") == ["2", "1", "0"]


def test_latest_state_clears_alarm_and_reject_does_not_create_alarm():
    run = RunData(
        metadata={},
        frames=(
            {"node_id": "1", "alarm_flags": "5", "reject_reason": ""},
            {"node_id": "2", "alarm_flags": "2", "reject_reason": ""},
            {"node_id": "1", "alarm_flags": "0", "reject_reason": ""},
            {"node_id": "3", "alarm_flags": "7", "reject_reason": "bad_tag"},
        ),
        serial_lines=(),
    )

    states = alarm_states(run)

    assert states["1"] == {"status": "ok", "flags": ()}
    assert states["2"] == {"status": "alarm", "flags": ("humidity",)}
    assert "3" not in states
    assert active_alarm_names(run) == ("humidity",)


def test_lost_frame_estimate_resets_at_epoch_and_counter_restart():
    run = RunData(
        metadata={},
        frames=(
            {"node_id": "1", "epoch": "1", "counter": "10", "reject_reason": ""},
            {"node_id": "1", "epoch": "1", "counter": "13", "reject_reason": ""},
            {"node_id": "1", "epoch": "2", "counter": "1", "reject_reason": ""},
            {"node_id": "1", "epoch": "2", "counter": "bad", "reject_reason": ""},
            {"node_id": "1", "epoch": "2", "counter": "4", "reject_reason": ""},
            {"node_id": "1", "epoch": "2", "counter": "3", "reject_reason": ""},
            {"node_id": "1", "epoch": "2", "counter": "4", "reject_reason": ""},
        ),
        serial_lines=(),
    )

    assert estimate_lost_frames(run) == 4


def test_invalid_alarm_flags_and_empty_topology_are_tolerated():
    assert alarm_flags("") == []
    assert alarm_flags("not-an-integer") == []
    assert topology_nodes("") == []
    assert topology_nodes(None) == []
