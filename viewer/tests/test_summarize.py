from viewer.viewer.run_reader import RunData
from viewer.viewer.summarize import (
    accepted_frames,
    alarm_flags,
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
