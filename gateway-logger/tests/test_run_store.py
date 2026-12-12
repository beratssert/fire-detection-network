import csv
import json
from datetime import UTC, datetime

import pytest
from gateway_logger.config import RunMetadata
from gateway_logger.frame_codec import DecodedFrame
from gateway_logger.run_store import FRAMES_COLUMNS, RunStore, current_logger_version

START = datetime(2026, 12, 5, 14, 30, 0, tzinfo=UTC)
END = datetime(2026, 12, 5, 14, 45, 0, tzinfo=UTC)
RX = datetime(2026, 12, 5, 14, 30, 1, 123456, tzinfo=UTC)
RUN_ID = "20261205T1430Z_lab_01"


def make_metadata(**overrides):
    values = {
        "run_id": RUN_ID,
        "site": "lab",
        "placement": "ground",
        "spreading_factor": 7,
        "bandwidth_khz": 125,
        "coding_rate": "4/5",
        "tx_power_dbm": 14,
        "distance_m": None,
        "topology": "1 -> 0",
        "firmware_version": None,
        "notes": "bench",
    }
    values.update(overrides)
    return RunMetadata(**values)


def open_store(tmp_path, metadata=None):
    return RunStore(
        tmp_path / "run",
        run_id=RUN_ID,
        metadata=metadata or make_metadata(),
        start_utc=START,
        logger_version="abc123",
    )


def read_frames(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle))


def test_creates_the_three_output_files_and_the_header(tmp_path):
    store = open_store(tmp_path)

    assert (store.run_dir / "serial.log").is_file()
    assert (store.run_dir / "frames.csv").is_file()
    assert (store.run_dir / "run.json").is_file()
    assert read_frames(store.run_dir / "frames.csv") == [FRAMES_COLUMNS]

    store.close(END)


def test_writes_every_serial_line_unchanged_with_a_time_stamp(tmp_path):
    store = open_store(tmp_path)

    store.write_serial(b"# start role=gateway fw=1a2b3c4", RX)
    store.write_serial(b"F,-87.5,6.25,none,00", RX)
    store.write_serial(b"\xff\x00", RX)
    store.close(END)

    raw = (store.run_dir / "serial.log").read_bytes()
    assert raw == (
        b"2026-12-05T14:30:01.123Z # start role=gateway fw=1a2b3c4\n"
        b"2026-12-05T14:30:01.123Z F,-87.5,6.25,none,00\n"
        b"2026-12-05T14:30:01.123Z \xff\x00\n"
    )


def test_writes_a_frame_row_with_the_contract_format(tmp_path):
    store = open_store(tmp_path)
    decoded = DecodedFrame(
        node_id=1,
        hop_count=1,
        epoch=1,
        counter=5,
        msg_type=1,
        alarm_flags=0,
        temperature_c=27.400000000000002,
        humidity_pct=45.0,
        gas_resistance_ohm=100000,
        battery_voltage_v=3.3,
    )

    store.write_frame(
        rx_time=RX,
        rssi=-87.5,
        snr=6.25,
        auth="none",
        frame_hex="01000101050000000100b40a9411a0860100e40c",
        decoded=decoded,
        reject_reason="",
    )
    store.close(END)

    rows = read_frames(store.run_dir / "frames.csv")
    assert rows[0] == FRAMES_COLUMNS
    assert rows[1] == [
        "1",
        RUN_ID,
        "1",
        "2026-12-05T14:30:01.123Z",
        "1",
        "5",
        "1",
        "0",
        "1",
        "27.40",
        "45.00",
        "100000",
        "3.300",
        "-87.5",
        "6.25",
        "",
        "",
        "01000101050000000100b40a9411a0860100e40c",
    ]


def test_writes_a_rejected_frame_with_empty_decoded_fields(tmp_path):
    store = open_store(tmp_path)

    store.write_frame(
        rx_time=RX,
        rssi=-87.5,
        snr=6.25,
        auth="bad_tag",
        frame_hex="00",
        decoded=DecodedFrame(),
        reject_reason="length",
    )
    store.close(END)

    row = read_frames(store.run_dir / "frames.csv")[1]
    assert row[FRAMES_COLUMNS.index("frame_id")] == "1"
    assert row[FRAMES_COLUMNS.index("node_id")] == ""
    assert row[FRAMES_COLUMNS.index("rssi")] == "-87.5"
    assert row[FRAMES_COLUMNS.index("snr")] == "6.25"
    assert row[FRAMES_COLUMNS.index("tag_ok")] == "false"
    assert row[FRAMES_COLUMNS.index("reject_reason")] == "length"
    assert row[FRAMES_COLUMNS.index("raw_frame")] == "00"


def test_tag_ok_is_true_for_an_ok_auth(tmp_path):
    store = open_store(tmp_path)

    store.write_frame(
        rx_time=RX,
        rssi=-87.5,
        snr=6.25,
        auth="ok",
        frame_hex="00",
        decoded=DecodedFrame(),
        reject_reason="",
    )
    store.close(END)

    row = read_frames(store.run_dir / "frames.csv")[1]
    assert row[FRAMES_COLUMNS.index("tag_ok")] == "true"


def test_writes_and_updates_the_run_metadata(tmp_path):
    store = open_store(tmp_path)
    run_json = store.run_dir / "run.json"

    first = json.loads(run_json.read_text(encoding="utf-8"))
    assert first == {
        "run_id": RUN_ID,
        "start_utc": "2026-12-05T14:30:00Z",
        "end_utc": None,
        "site": "lab",
        "placement": "ground",
        "spreading_factor": 7,
        "bandwidth_khz": 125,
        "coding_rate": "4/5",
        "tx_power_dbm": 14,
        "distance_m": None,
        "topology": "1 -> 0",
        "firmware_version": None,
        "logger_version": "abc123",
        "notes": "bench",
    }

    store.set_firmware_version("1a2b3c4")
    second = json.loads(run_json.read_text(encoding="utf-8"))
    assert second["firmware_version"] == "1a2b3c4"

    store.close(END)
    third = json.loads(run_json.read_text(encoding="utf-8"))
    assert third["end_utc"] == "2026-12-05T14:45:00Z"


def test_gateway_firmware_version_replaces_the_configured_version(tmp_path):
    store = open_store(tmp_path, make_metadata(firmware_version="configured"))

    assert store.set_firmware_version("gateway") is True

    store.close(END)
    data = json.loads((store.run_dir / "run.json").read_text(encoding="utf-8"))
    assert data["firmware_version"] == "gateway"


def test_refuses_an_existing_run_directory(tmp_path):
    (tmp_path / "run").mkdir()

    with pytest.raises(FileExistsError):
        open_store(tmp_path)


def test_close_can_be_called_twice(tmp_path):
    store = open_store(tmp_path)

    store.close(END)
    store.close(END)

    data = json.loads((store.run_dir / "run.json").read_text(encoding="utf-8"))
    assert data["end_utc"] == "2026-12-05T14:45:00Z"


def test_reads_the_logger_version_from_git(monkeypatch):
    class Result:
        stdout = "abc1234-dirty\n"

    def fake_run(*args, **kwargs):
        # --exclude=* keeps a milestone tag from replacing the commit hash (docs/data-model.md, #20)
        assert args[0] == ["git", "describe", "--always", "--dirty", "--exclude=*"]
        return Result()

    monkeypatch.setattr("gateway_logger.run_store.subprocess.run", fake_run)

    assert current_logger_version() == "abc1234-dirty"


def test_returns_none_when_git_is_not_available(monkeypatch):
    def fake_run(*args, **kwargs):
        raise OSError("git missing")

    monkeypatch.setattr("gateway_logger.run_store.subprocess.run", fake_run)

    assert current_logger_version() is None
