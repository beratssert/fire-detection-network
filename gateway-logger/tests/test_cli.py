import csv
import json
import re
from threading import Event

import pytest
from gateway_logger.cli import main

RUN_ID = "20261205T1430Z_lab_01"
HEARTBEAT = b"F,-87.5,6.25,none,01000101050000000100b40a9411a0860100e40c\n"
ALARM = b"F,-91.0,-2.50,none,01000101060000000204b50a8a11e02e0000e20c\r\n"


class FakePort:
    def __init__(self, lines, stop_event):
        self.lines = list(lines)
        self.stop_event = stop_event
        self.closed = False

    def readline(self):
        if self.lines:
            return self.lines.pop(0)
        self.stop_event.set()
        return b""

    def close(self):
        self.closed = True


def read_frames(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle))


def run_logger(tmp_path, lines, *extra_args):
    stop = Event()
    port = FakePort(lines, stop)
    result = main(
        ["--port", "fake", "--out", str(tmp_path), *extra_args],
        port=port,
        stop_event=stop,
    )
    return result, port


def test_runs_the_logger_end_to_end(tmp_path):
    lines = [
        b"# start role=gateway fw=1a2b3c4\n",
        HEARTBEAT,
        ALARM,
        b"garbage\n",
        b"F,-1,0,none,zz\n",
        b"# crc_error rssi=-118.0 snr=-9.75\n",
        b"F,-1,0,none,00\n",
    ]

    result, port = run_logger(tmp_path, lines, "--run-id", RUN_ID, "--site", "lab")

    assert result == 0
    assert port.closed is True
    run_dir = tmp_path / RUN_ID
    serial_lines = (run_dir / "serial.log").read_bytes().splitlines()
    assert len(serial_lines) == 7
    assert serial_lines[1].endswith(b" " + HEARTBEAT.rstrip(b"\n"))
    assert serial_lines[2].endswith(b" " + ALARM.rstrip(b"\r\n"))

    rows = read_frames(run_dir / "frames.csv")
    assert len(rows) == 4
    assert rows[1][0] == "1"
    assert rows[1][2] == "1"
    assert rows[1][9] == "27.40"
    assert rows[1][14] == "6.25"
    assert rows[1][16] == ""
    assert rows[2][0] == "2"
    assert rows[2][7] == "4"
    assert rows[2][9] == "27.41"
    assert rows[3][0] == "3"
    assert rows[3][2] == ""
    assert rows[3][16] == "length"
    assert rows[3][17] == "00"

    run_json = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert run_json["run_id"] == RUN_ID
    assert run_json["site"] == "lab"
    assert run_json["firmware_version"] == "1a2b3c4"
    assert run_json["logger_version"] is None or isinstance(run_json["logger_version"], str)
    assert run_json["end_utc"] is not None


def test_writes_an_empty_frame_as_a_length_rejection(tmp_path):
    result, _ = run_logger(
        tmp_path,
        [b"F,-120.0,-20.00,none,\n"],
        "--run-id",
        RUN_ID,
        "--site",
        "lab",
    )

    assert result == 0
    rows = read_frames(tmp_path / RUN_ID / "frames.csv")
    assert len(rows) == 2
    assert rows[1][16] == "length"
    assert rows[1][17] == ""


def test_keeps_an_unterminated_final_fragment_out_of_frames_csv(tmp_path):
    fragment = b"F,-87.5,6.25,none,01000101050000000100b40a9411a0860100e40c"

    result, _ = run_logger(tmp_path, [fragment], "--run-id", RUN_ID, "--site", "lab")

    assert result == 0
    run_dir = tmp_path / RUN_ID
    assert read_frames(run_dir / "frames.csv") == [
        [
            "frame_id",
            "run_id",
            "node_id",
            "rx_time",
            "epoch",
            "counter",
            "msg_type",
            "alarm_flags",
            "hop_count",
            "temperature",
            "humidity",
            "gas_resistance",
            "battery_voltage",
            "rssi",
            "snr",
            "tag_ok",
            "reject_reason",
            "raw_frame",
        ]
    ]
    assert (run_dir / "serial.log").read_bytes().split(b" ", 1)[1] == fragment + b"\n"


def test_logs_the_overflow_diagnostic_without_creating_a_frame(tmp_path):
    result, _ = run_logger(tmp_path, [b"# overflow dropped=3\n"], "--run-id", RUN_ID, "--site", "lab")

    assert result == 0
    run_dir = tmp_path / RUN_ID
    assert len(read_frames(run_dir / "frames.csv")) == 1
    assert (run_dir / "serial.log").read_bytes().split(b" ", 1)[1] == b"# overflow dropped=3\n"


def test_generates_a_run_id_when_none_is_given(tmp_path):
    result, _ = run_logger(tmp_path, [b"# start role=gateway fw=abc\n"], "--site", "campus")

    assert result == 0
    folders = list(tmp_path.iterdir())
    assert len(folders) == 1
    assert re.fullmatch(r"\d{8}T\d{4}Z_campus_01", folders[0].name)


def test_warns_and_records_gateway_firmware_when_configured_version_differs(capsys, tmp_path):
    result, _ = run_logger(
        tmp_path,
        [b"# start role=gateway fw=reported\n"],
        "--run-id",
        RUN_ID,
        "--site",
        "lab",
        "--firmware-version",
        "configured",
    )

    assert result == 0
    assert "configured firmware_version 'configured'" in capsys.readouterr().err
    data = json.loads((tmp_path / RUN_ID / "run.json").read_text(encoding="utf-8"))
    assert data["firmware_version"] == "reported"


def test_refuses_to_start_without_a_site_or_run_id(tmp_path):
    stop = Event()
    port = FakePort([], stop)

    with pytest.raises(SystemExit):
        main(["--port", "fake", "--out", str(tmp_path)], port=port, stop_event=stop)


def test_reports_a_cli_error_when_the_port_cannot_be_opened(capsys, tmp_path, monkeypatch):
    def fail_to_open(port):
        raise OSError("no such port")

    monkeypatch.setattr("gateway_logger.cli.open_serial", fail_to_open)

    with pytest.raises(SystemExit) as error:
        main(["--port", "missing", "--run-id", RUN_ID, "--out", str(tmp_path)])

    assert error.value.code == 2
    stderr = capsys.readouterr().err
    assert "no such port" in stderr
    assert "Traceback" not in stderr
    assert not (tmp_path / RUN_ID).exists()


def test_reads_metadata_from_a_config_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = tmp_path / "run.meta.json"
    config.write_text(
        json.dumps(
            {
                "site": "lab",
                "placement": "trunk_2.5m",
                "spreading_factor": 9,
                "bandwidth_khz": 125,
                "coding_rate": "4/5",
                "tx_power_dbm": 14,
                "notes": "from config",
            }
        ),
        encoding="utf-8",
    )

    result, _ = run_logger(tmp_path, [b"# start role=gateway fw=abc\n"], "--run-id", RUN_ID, "--config", str(config))

    assert result == 0
    data = json.loads((tmp_path / RUN_ID / "run.json").read_text(encoding="utf-8"))
    assert data["site"] == "lab"
    assert data["placement"] == "trunk_2.5m"
    assert data["spreading_factor"] == 9
    assert data["notes"] == "from config"


def test_a_cli_value_overrides_the_config_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = tmp_path / "run.meta.json"
    config.write_text(json.dumps({"site": "forest", "notes": "from config"}), encoding="utf-8")

    result, _ = run_logger(
        tmp_path,
        [b"# start role=gateway fw=abc\n"],
        "--run-id",
        RUN_ID,
        "--config",
        str(config),
        "--site",
        "lab",
        "--notes",
        "from cli",
    )

    assert result == 0
    data = json.loads((tmp_path / RUN_ID / "run.json").read_text(encoding="utf-8"))
    assert data["site"] == "lab"
    assert data["notes"] == "from cli"


def test_derives_the_site_from_an_explicit_run_id(tmp_path):
    result, _ = run_logger(tmp_path, [], "--run-id", "20261205T1430Z_forest_01")

    assert result == 0
    data = json.loads((tmp_path / "20261205T1430Z_forest_01" / "run.json").read_text(encoding="utf-8"))
    assert data["site"] == "forest"


def test_rejects_a_site_that_disagrees_with_the_run_id(tmp_path):
    with pytest.raises(SystemExit):
        run_logger(tmp_path, [], "--run-id", RUN_ID, "--site", "forest")


@pytest.mark.parametrize(
    "extra_args",
    [
        ("--run-id", "not-a-run-id"),
        ("--run-id", RUN_ID, "--site", "lab", "--spreading-factor", "6"),
    ],
)
def test_reports_invalid_metadata_as_a_cli_error(extra_args, capsys, tmp_path):
    with pytest.raises(SystemExit) as error:
        run_logger(tmp_path, [], *extra_args)

    assert error.value.code == 2
    stderr = capsys.readouterr().err
    assert "error:" in stderr
    assert "Traceback" not in stderr


def test_reports_an_existing_run_folder_as_a_cli_error(capsys, tmp_path):
    (tmp_path / RUN_ID).mkdir()

    with pytest.raises(SystemExit) as error:
        run_logger(tmp_path, [], "--run-id", RUN_ID, "--site", "lab")

    assert error.value.code == 2
    stderr = capsys.readouterr().err
    assert "run folder already exists" in stderr
    assert "Traceback" not in stderr


def test_writes_the_end_time_when_the_reader_is_interrupted(tmp_path):
    class InterruptingPort:
        def __init__(self):
            self.closed = False

        def readline(self):
            raise KeyboardInterrupt

        def close(self):
            self.closed = True

    port = InterruptingPort()
    stop = Event()

    result = main(
        ["--port", "fake", "--run-id", RUN_ID, "--site", "lab", "--out", str(tmp_path)],
        port=port,
        stop_event=stop,
    )

    assert result == 0
    assert port.closed is True
    data = json.loads((tmp_path / RUN_ID / "run.json").read_text(encoding="utf-8"))
    assert data["end_utc"] is not None
