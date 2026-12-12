import json
from datetime import UTC, datetime

import pytest
from gateway_logger.config import RunMetadata
from gateway_logger.frame_codec import evaluate_frame
from gateway_logger.run_store import FRAMES_COLUMNS, RunStore
from run_viewer.run_reader import FRAME_COLUMNS, list_runs, parse_utc, read_run

RUN_ID = "20261205T1430Z_lab_01"
HEADER = ",".join(FRAMES_COLUMNS) + "\n"
HEARTBEAT = (
    f"1,{RUN_ID},1,2026-12-05T14:30:01.123Z,1,5,1,0,1,27.40,45.00,100000,3.300,-87.5,6.25,,,"
    "01000101050000000100b40a9411a0860100e40c\n"
)
ALARM = (
    f"2,{RUN_ID},1,2026-12-05T14:31:01.500Z,1,6,2,4,1,27.41,44.90,12000,3.298,-91.0,-2.50,,,"
    "01000101060000000204b50a8a11e02e0000e20c\n"
)
REJECTED = f"3,{RUN_ID},,2026-12-05T14:32:00.000Z,,,,,,,,,,-120.0,-20.00,,length,00\n"
RUN_JSON = {
    "run_id": RUN_ID,
    "start_utc": "2026-12-05T14:30:00Z",
    "end_utc": "2026-12-05T14:45:00Z",
    "site": "lab",
    "placement": None,
    "spreading_factor": 7,
    "bandwidth_khz": 125,
    "coding_rate": "4/5",
    "tx_power_dbm": 14,
    "distance_m": None,
    "topology": "1 -> 0",
    "firmware_version": "1a2b3c4",
    "logger_version": "5d6e7f8",
    "notes": None,
}
SERIAL = (
    "2026-12-05T14:30:00.900Z # start role=gateway fw=1a2b3c4\n"
    "2026-12-05T14:30:01.123Z F,-87.5,6.25,none,01000101050000000100b40a9411a0860100e40c\n"
)


def make_run(tmp_path, frames=HEADER + HEARTBEAT + ALARM, run_json=RUN_JSON, serial=SERIAL, name=RUN_ID):
    run_dir = tmp_path / name
    run_dir.mkdir()
    if frames is not None:
        (run_dir / "frames.csv").write_text(frames, encoding="utf-8")
    if run_json is not None:
        text = run_json if isinstance(run_json, str) else json.dumps(run_json)
        (run_dir / "run.json").write_text(text, encoding="utf-8")
    if serial is not None:
        (run_dir / "serial.log").write_text(serial, encoding="utf-8")
    return run_dir


def snapshot(folder):
    return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in sorted(folder.iterdir())}


def test_frame_columns_are_the_logger_columns():
    assert list(FRAME_COLUMNS) == list(FRAMES_COLUMNS)


def test_fixture_rows_have_every_column():
    for row in (HEARTBEAT, ALARM, REJECTED):
        assert len(row.rstrip("\n").split(",")) == len(FRAMES_COLUMNS)


def test_reads_what_the_logger_writes(tmp_path):
    # Round trip with the logger's own writer, so that the viewer follows the real file format (suggestion S7).
    start = datetime(2026, 12, 5, 14, 30, 0, tzinfo=UTC)
    store = RunStore(
        tmp_path / RUN_ID,
        run_id=RUN_ID,
        metadata=RunMetadata(run_id=RUN_ID, site="lab", spreading_factor=7, topology="1 -> 0"),
        start_utc=start,
        logger_version="5d6e7f8",
    )
    heartbeat = "01000101050000000100b40a9411a0860100e40c"
    wrong_type = "01000101070000000300b40a9411a0860100e40c"  # message type 3 is reserved
    for second, frame_hex in ((1, heartbeat), (2, wrong_type), (3, "00")):
        rx_time = datetime(2026, 12, 5, 14, 30, second, 250000, tzinfo=UTC)
        store.write_serial(f"F,-87.5,6.25,none,{frame_hex}".encode(), rx_time)
        decoded, reason = evaluate_frame(bytes.fromhex(frame_hex), "none")
        store.write_frame(
            rx_time=rx_time,
            rssi=-87.5,
            snr=6.25,
            auth="none",
            frame_hex=frame_hex,
            decoded=decoded,
            reject_reason=reason,
        )
    store.close(datetime(2026, 12, 5, 14, 45, 0, tzinfo=UTC))

    run = read_run(tmp_path / RUN_ID)

    assert run.warnings == ()
    assert run.finished is True
    assert run.info["topology"] == "1 -> 0"
    assert [f.frame_id for f in run.frames] == [1, 2, 3]
    accepted, wrong, short = run.frames
    assert accepted.accepted is True
    assert (accepted.node_id, accepted.counter, accepted.msg_type) == (1, 5, 1)
    assert accepted.temperature == pytest.approx(27.40)
    assert accepted.battery_voltage == pytest.approx(3.300)
    assert accepted.rx_time == datetime(2026, 12, 5, 14, 30, 1, 250000, tzinfo=UTC)
    assert wrong.reject_reason == "msg_type"
    assert wrong.counter == 7  # a frame rejected for its type still has a counter (used for lost frames)
    assert short.reject_reason == "length"
    assert short.node_id is None
    assert len(run.serial) == 3
    assert run.serial[2].text == "F,-87.5,6.25,none,00"


def test_parse_utc():
    assert parse_utc("2026-12-05T14:30:01.123Z") == datetime(2026, 12, 5, 14, 30, 1, 123000, tzinfo=UTC)
    assert parse_utc("2026-12-05T14:30:00Z") == datetime(2026, 12, 5, 14, 30, 0, tzinfo=UTC)
    for bad in ("2026-12-05 14:30:00", "2026-12-05T14:30:00", "", "yesterday"):
        with pytest.raises(ValueError):
            parse_utc(bad)


def test_reads_a_finished_run(tmp_path):
    run = read_run(make_run(tmp_path))

    assert run.run_id == RUN_ID
    assert run.finished is True
    assert run.warnings == ()
    assert run.info["topology"] == "1 -> 0"
    assert len(run.frames) == 2

    heartbeat, alarm = run.frames
    assert heartbeat.frame_id == 1
    assert heartbeat.node_id == 1
    assert heartbeat.rx_time == datetime(2026, 12, 5, 14, 30, 1, 123000, tzinfo=UTC)
    assert (heartbeat.epoch, heartbeat.counter, heartbeat.msg_type) == (1, 5, 1)
    assert (heartbeat.alarm_flags, heartbeat.hop_count) == (0, 1)
    assert heartbeat.temperature == pytest.approx(27.40)
    assert heartbeat.humidity == pytest.approx(45.00)
    assert heartbeat.gas_resistance == 100000
    assert isinstance(heartbeat.gas_resistance, int)
    assert heartbeat.battery_voltage == pytest.approx(3.300)
    assert heartbeat.rssi == pytest.approx(-87.5)
    assert heartbeat.snr == pytest.approx(6.25)
    assert heartbeat.tag_ok is None
    assert heartbeat.reject_reason is None
    assert heartbeat.accepted is True
    assert heartbeat.raw_frame == "01000101050000000100b40a9411a0860100e40c"
    assert (alarm.msg_type, alarm.alarm_flags, alarm.counter) == (2, 4, 6)
    assert alarm.snr == pytest.approx(-2.50)


def test_reads_the_serial_log(tmp_path):
    run = read_run(make_run(tmp_path))

    assert len(run.serial) == 2
    assert run.serial[0].rx_time == datetime(2026, 12, 5, 14, 30, 0, 900000, tzinfo=UTC)
    assert run.serial[0].text == "# start role=gateway fw=1a2b3c4"
    assert run.serial[1].text.startswith("F,-87.5,6.25,none,")


def test_a_serial_line_without_a_time_stamp_is_kept(tmp_path):
    run = read_run(make_run(tmp_path, serial="garbage line\n"))

    assert run.serial[0].rx_time is None
    assert run.serial[0].text == "garbage line"


def test_a_rejected_frame_has_empty_fields(tmp_path):
    run = read_run(make_run(tmp_path, frames=HEADER + REJECTED))

    frame = run.frames[0]
    assert frame.accepted is False
    assert frame.reject_reason == "length"
    assert frame.node_id is None
    assert frame.counter is None
    assert frame.temperature is None
    assert frame.rssi == pytest.approx(-120.0)
    assert frame.raw_frame == "00"


def test_tag_ok_values(tmp_path):
    ok = HEARTBEAT.replace(",-87.5,6.25,,,", ",-87.5,6.25,true,,")
    bad = ALARM.replace(",-91.0,-2.50,,,", ",-91.0,-2.50,false,bad_tag,")
    run = read_run(make_run(tmp_path, frames=HEADER + ok + bad))

    assert run.frames[0].tag_ok is True
    assert run.frames[1].tag_ok is False
    assert run.frames[1].reject_reason == "bad_tag"
    assert run.frames[1].accepted is False


def test_a_run_that_is_still_being_written(tmp_path):
    # The logger is writing: end_utc is null and the last lines have no line end yet.
    live = dict(RUN_JSON, end_utc=None)
    run_dir = make_run(
        tmp_path,
        frames=HEADER + HEARTBEAT + ALARM[:30],
        run_json=live,
        serial=SERIAL + "2026-12-05T14:31:01.500Z F,-91.0,-2.5",
    )

    run = read_run(run_dir)

    assert run.finished is False
    assert [f.frame_id for f in run.frames] == [1]
    assert len(run.serial) == 2
    assert run.warnings == ()  # a half-written last line is normal, not a problem


def test_a_broken_row_is_skipped_with_a_warning(tmp_path):
    short_row = f"2,{RUN_ID},1\n"
    bad_value = ALARM.replace("2026-12-05T14:31:01.500Z", "not-a-time").replace("2,", "7,", 1)
    run = read_run(make_run(tmp_path, frames=HEADER + HEARTBEAT + short_row + bad_value))

    assert [f.frame_id for f in run.frames] == [1]
    assert len(run.warnings) == 2
    assert any("7" in w for w in run.warnings)


def test_a_wrong_header_gives_no_frames_and_a_warning(tmp_path):
    run = read_run(make_run(tmp_path, frames="a,b,c\n1,2,3\n"))

    assert run.frames == ()
    assert len(run.warnings) == 1
    assert "frames.csv" in run.warnings[0]


def test_an_empty_frames_file_has_no_frames(tmp_path):
    run = read_run(make_run(tmp_path, frames=""))

    assert run.frames == ()


def test_missing_files_give_warnings(tmp_path):
    run = read_run(make_run(tmp_path, frames=None, run_json=None, serial=None))

    assert run.run_id == RUN_ID  # from the folder name
    assert run.info == {}
    assert run.finished is False
    assert run.frames == ()
    assert run.serial == ()
    assert len(run.warnings) == 3


def test_a_half_written_run_json_gives_a_warning(tmp_path):
    run = read_run(make_run(tmp_path, run_json='{"run_id": "2026'))

    assert run.info == {}
    assert run.run_id == RUN_ID
    assert len(run.warnings) == 1
    assert "run.json" in run.warnings[0]
    assert len(run.frames) == 2


def test_a_missing_run_folder_gives_an_empty_run(tmp_path):
    run = read_run(tmp_path / "nothing_here")

    assert run.frames == ()
    assert run.warnings


def test_reading_changes_nothing(tmp_path):
    run_dir = make_run(tmp_path, frames=HEADER + HEARTBEAT + ALARM[:30])
    before = snapshot(run_dir)

    read_run(run_dir)
    read_run(run_dir)

    assert snapshot(run_dir) == before


def test_list_runs_newest_first(tmp_path):
    older = make_run(tmp_path, name="20261205T1430Z_lab_01")
    newer = make_run(tmp_path, name="20261206T0900Z_campus_01", frames=None, serial=None)
    (tmp_path / "not_a_run").mkdir()
    (tmp_path / "file.txt").write_text("x", encoding="utf-8")

    assert list_runs(tmp_path) == [newer, older]
    assert list_runs(tmp_path / "missing") == []


def test_a_run_json_that_is_no_object_gives_a_warning(tmp_path):
    run = read_run(make_run(tmp_path, run_json="[1, 2, 3]"))

    assert run.info == {}
    assert run.run_id == RUN_ID
    assert len(run.warnings) == 1
    assert "run.json" in run.warnings[0]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (",-87.5,6.25,,,", ",-87.5,6.25,maybe,,"),  # tag_ok neither true nor false
        (",-87.5,6.25,", ",nan,6.25,"),  # RSSI not finite
        (",-87.5,6.25,", ",-87.5,inf,"),  # SNR not finite
        (",1,5,1,0,1,", ",1,five,1,0,1,"),  # counter not an integer
    ],
)
def test_an_invalid_value_skips_the_row_with_a_warning(tmp_path, old, new):
    run = read_run(make_run(tmp_path, frames=HEADER + HEARTBEAT.replace(old, new, 1) + ALARM))

    assert [f.frame_id for f in run.frames] == [2]
    assert len(run.warnings) == 1
    assert "1" in run.warnings[0]


def test_bytes_that_are_no_utf8_in_the_serial_log_are_kept(tmp_path):
    # The logger writes the gateway lines unchanged in binary mode, so a disturbed line may hold any byte.
    run_dir = make_run(tmp_path, serial=None)
    (run_dir / "serial.log").write_bytes(b"2026-12-05T14:30:01.123Z F,\xff\xfe broken\n" + SERIAL.encode())

    run = read_run(run_dir)

    assert len(run.serial) == 3
    assert run.serial[0].rx_time == datetime(2026, 12, 5, 14, 30, 1, 123000, tzinfo=UTC)
    assert run.serial[0].text.startswith("F,")
    assert run.serial[0].text.endswith(" broken")
    assert run.warnings == ()
