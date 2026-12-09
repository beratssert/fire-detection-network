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


@pytest.mark.parametrize(
    ("version", "words"),
    [("1a2b3c4-dirty", ("'1a2b3c4-dirty'", "uncommitted changes")), ("unknown", ("'unknown'", "without git"))],
)
def test_warns_once_about_a_gateway_firmware_that_is_not_a_commit(capsys, tmp_path, version, words):
    start = f"# start role=gateway fw={version}\n".encode()
    result, _ = run_logger(tmp_path, [start, HEARTBEAT, start], "--run-id", RUN_ID, "--site", "lab")

    assert result == 0
    err = capsys.readouterr().err
    warnings = [line for line in err.splitlines() if line.startswith("warning: gateway firmware")]
    assert len(warnings) == 1
    for word in (*words, "not for a measurement"):
        assert word in warnings[0]
    data = json.loads((tmp_path / RUN_ID / "run.json").read_text(encoding="utf-8"))
    assert data["firmware_version"] == version


def test_warns_about_a_configured_firmware_version_that_is_not_a_commit(capsys, tmp_path):
    result, _ = run_logger(
        tmp_path, [HEARTBEAT], "--run-id", RUN_ID, "--site", "lab", "--firmware-version", "1a2b3c4-dirty"
    )

    assert result == 0
    err = capsys.readouterr().err
    assert err.count("warning: gateway firmware '1a2b3c4-dirty'") == 1
    data = json.loads((tmp_path / RUN_ID / "run.json").read_text(encoding="utf-8"))
    assert data["firmware_version"] == "1a2b3c4-dirty"


def test_no_second_warning_when_the_start_line_repeats_the_configured_version(capsys, tmp_path):
    result, _ = run_logger(
        tmp_path,
        [b"# start role=gateway fw=1a2b3c4-dirty\n"],
        "--run-id",
        RUN_ID,
        "--site",
        "lab",
        "--firmware-version",
        "1a2b3c4-dirty",
    )

    assert result == 0
    err = capsys.readouterr().err
    assert err.count("warning: gateway firmware '1a2b3c4-dirty'") == 1


def test_no_warning_for_a_gateway_firmware_built_from_a_commit(capsys, tmp_path):
    result, _ = run_logger(tmp_path, [b"# start role=gateway fw=1a2b3c4\n"], "--run-id", RUN_ID, "--site", "lab")

    assert result == 0
    assert "warning" not in capsys.readouterr().err


def test_refuses_to_start_without_a_site_or_run_id(tmp_path):
    stop = Event()
    port = FakePort([], stop)

    with pytest.raises(SystemExit):
        main(["--port", "fake", "--out", str(tmp_path)], port=port, stop_event=stop)


def assert_user_error(capsys, error, *words):
    """A user error ends with argparse's message (exit code 2), not with a traceback (#20)."""
    assert error.value.code == 2
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert "error:" in err
    for word in words:
        assert word in err


def test_does_not_create_a_run_when_the_port_cannot_be_opened(tmp_path, monkeypatch, capsys):
    def fail_to_open(port):
        raise OSError("no such port")

    monkeypatch.setattr("gateway_logger.cli.open_serial", fail_to_open)

    with pytest.raises(SystemExit) as error:
        main(["--port", "missing", "--run-id", RUN_ID, "--out", str(tmp_path)])

    assert_user_error(capsys, error, "missing", "no such port")
    assert not (tmp_path / RUN_ID).exists()


def test_a_serial_exception_is_a_user_error(tmp_path, monkeypatch, capsys):
    import serial

    def fail_to_open(port):
        raise serial.SerialException("could not open port /dev/ttyACM9")

    monkeypatch.setattr("gateway_logger.cli.open_serial", fail_to_open)

    with pytest.raises(SystemExit) as error:
        main(["--port", "/dev/ttyACM9", "--run-id", RUN_ID, "--out", str(tmp_path)])

    assert_user_error(capsys, error, "/dev/ttyACM9")
    assert not (tmp_path / RUN_ID).exists()


def test_an_invalid_run_id_is_a_user_error(tmp_path, capsys):
    with pytest.raises(SystemExit) as error:
        run_logger(tmp_path, [HEARTBEAT], "--run-id", "not-a-run-id")

    assert_user_error(capsys, error, "not-a-run-id")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("option", "value", "field"),
    [
        ("--spreading-factor", "6", "spreading_factor"),
        ("--spreading-factor", "13", "spreading_factor"),
        ("--bandwidth-khz", "0", "bandwidth_khz"),
        ("--distance-m", "-1", "distance_m"),
    ],
)
def test_a_value_out_of_range_is_a_user_error(tmp_path, capsys, option, value, field):
    with pytest.raises(SystemExit) as error:
        run_logger(tmp_path, [HEARTBEAT], "--run-id", RUN_ID, option, value)

    assert_user_error(capsys, error, field)
    assert list(tmp_path.iterdir()) == []


def test_an_existing_run_folder_is_a_user_error_and_is_not_touched(tmp_path, capsys):
    run_dir = tmp_path / RUN_ID
    run_dir.mkdir()
    (run_dir / "frames.csv").write_text("earlier run\n", encoding="utf-8")

    stop = Event()
    port = FakePort([HEARTBEAT], stop)
    with pytest.raises(SystemExit) as error:
        main(["--port", "fake", "--out", str(tmp_path), "--run-id", RUN_ID], port=port, stop_event=stop)

    assert_user_error(capsys, error, RUN_ID)
    assert port.closed is True
    assert sorted(p.name for p in run_dir.iterdir()) == ["frames.csv"]
    assert (run_dir / "frames.csv").read_text(encoding="utf-8") == "earlier run\n"


def test_an_unwritable_output_folder_is_a_user_error(tmp_path, monkeypatch, capsys):
    # Any OSError while the run folder is created (e.g. no write permission on --out) is a user error.
    def refuse(run_dir, **kwargs):
        raise PermissionError(13, "Permission denied", str(run_dir))

    monkeypatch.setattr("gateway_logger.cli.RunStore", refuse)
    stop = Event()
    port = FakePort([HEARTBEAT], stop)
    with pytest.raises(SystemExit) as error:
        main(["--port", "fake", "--out", str(tmp_path), "--run-id", RUN_ID], port=port, stop_event=stop)

    assert_user_error(capsys, error, "Permission denied")
    assert port.closed is True


def test_a_fragment_at_the_end_of_the_run_goes_to_the_serial_log_only(tmp_path):
    # Ctrl+C in the middle of a line: the last chunk has no line end, even if it looks like a whole frame (#20).
    fragment = HEARTBEAT.rstrip(b"\n")
    result, _ = run_logger(tmp_path, [ALARM, fragment], "--run-id", RUN_ID)

    assert result == 0
    run_dir = tmp_path / RUN_ID
    serial_lines = (run_dir / "serial.log").read_bytes().splitlines()
    assert len(serial_lines) == 2
    assert serial_lines[1].endswith(b" " + fragment)
    rows = read_frames(run_dir / "frames.csv")
    assert len(rows) == 2  # header and the alarm, not the fragment
    assert rows[1][2] == "1"
    assert rows[1][9] == "27.41"


def test_a_short_fragment_at_the_end_is_no_length_row(tmp_path):
    result, _ = run_logger(tmp_path, [HEARTBEAT, b"F,-87.5,6.25,none,0100"], "--run-id", RUN_ID)

    assert result == 0
    rows = read_frames(tmp_path / RUN_ID / "frames.csv")
    assert len(rows) == 2
    assert all(row[16] != "length" for row in rows[1:])
    assert len((tmp_path / RUN_ID / "serial.log").read_bytes().splitlines()) == 2


def test_records_the_overflow_example_line(tmp_path):
    # The fifth example line of docs/serial-protocol.md.
    lines = [b"# start role=gateway fw=1a2b3c4\n", HEARTBEAT, b"# overflow dropped=3\n", ALARM]
    result, _ = run_logger(tmp_path, lines, "--run-id", RUN_ID)

    assert result == 0
    run_dir = tmp_path / RUN_ID
    serial_lines = (run_dir / "serial.log").read_bytes().splitlines()
    assert len(serial_lines) == 4
    assert serial_lines[2].endswith(b" # overflow dropped=3")
    rows = read_frames(run_dir / "frames.csv")
    assert len(rows) == 3  # the diagnostic line is no frame row
    assert [row[0] for row in rows[1:]] == ["1", "2"]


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


class PulledPort:
    """A port that delivers some lines and then disappears, as when the USB cable is pulled."""

    def __init__(self, lines, error, close_error=None):
        self.lines = list(lines)
        self.error = error
        self.close_error = close_error
        self.closed = False

    def readline(self):
        if self.lines:
            return self.lines.pop(0)
        raise self.error

    def close(self):
        self.closed = True
        if self.close_error is not None:
            raise self.close_error


def run_with_pulled_port(tmp_path, port):
    return main(
        ["--port", "/dev/ttyACM0", "--run-id", RUN_ID, "--out", str(tmp_path)],
        port=port,
        stop_event=Event(),
    )


@pytest.mark.parametrize("error_type", ["serial", "os"])
def test_a_pulled_usb_cable_ends_the_run_with_a_message(tmp_path, capsys, error_type):
    import serial

    if error_type == "serial":
        error = serial.SerialException("device reports readiness to read but returned no data")
    else:
        error = OSError(5, "Input/output error")
    port = PulledPort([b"# start role=gateway fw=1a2b3c4\n", HEARTBEAT], error)

    result = run_with_pulled_port(tmp_path, port)

    assert result == 1
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert "usage:" not in err
    assert err.count("\n") == 1
    assert err.startswith("error: serial port /dev/ttyACM0 lost during the run")
    assert str(tmp_path / RUN_ID) in err
    assert port.closed is True
    run_dir = tmp_path / RUN_ID
    assert len((run_dir / "serial.log").read_bytes().splitlines()) == 2
    assert len(read_frames(run_dir / "frames.csv")) == 2  # header and the heartbeat received before
    assert json.loads((run_dir / "run.json").read_text(encoding="utf-8"))["end_utc"] is not None


def test_an_error_while_closing_the_lost_port_is_ignored(tmp_path, capsys):
    import serial

    port = PulledPort([HEARTBEAT], serial.SerialException("gone"), close_error=OSError(19, "No such device"))

    result = run_with_pulled_port(tmp_path, port)

    assert result == 1
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert err.startswith("error: serial port /dev/ttyACM0 lost during the run")  # suggestion S23
    assert port.closed is True
    assert json.loads((tmp_path / RUN_ID / "run.json").read_text(encoding="utf-8"))["end_utc"] is not None


def test_no_free_run_number_is_a_user_error(tmp_path, monkeypatch, capsys):
    # The error branch of generate_run_id, untested in #39 (review of #39).
    def full(start, site, out_dir):
        raise ValueError("no free run number for 20261205T1430Z_lab_01..99")

    monkeypatch.setattr("gateway_logger.cli.generate_run_id", full)

    with pytest.raises(SystemExit) as error:
        run_logger(tmp_path, [HEARTBEAT], "--site", "lab")

    assert_user_error(capsys, error, "no free run number")
    assert list(tmp_path.iterdir()) == []


def test_the_fragment_read_before_the_cable_is_pulled_is_kept(tmp_path, capsys):
    # suggestion S21: serial.log keeps every byte received, also half a line when the port disappears
    import serial

    port = PulledPort([HEARTBEAT, b"F,-87.5,6.25,none,0100"], serial.SerialException("gone"))

    assert run_with_pulled_port(tmp_path, port) == 1
    run_dir = tmp_path / RUN_ID
    serial_lines = (run_dir / "serial.log").read_bytes().splitlines()
    assert len(serial_lines) == 2
    assert serial_lines[1].endswith(b" F,-87.5,6.25,none,0100")
    assert len(read_frames(run_dir / "frames.csv")) == 2  # the fragment is no frame row


def test_the_fragment_is_kept_at_ctrl_c(tmp_path):
    class InterruptedPort(PulledPort):
        def readline(self):
            if self.lines:
                return self.lines.pop(0)
            raise KeyboardInterrupt

    port = InterruptedPort([HEARTBEAT, b"F,-87.5"], None)

    assert run_with_pulled_port(tmp_path, port) == 0
    serial_lines = (tmp_path / RUN_ID / "serial.log").read_bytes().splitlines()
    assert serial_lines[-1].endswith(b" F,-87.5")


def test_a_write_error_is_not_reported_as_a_lost_port(tmp_path, monkeypatch, capsys):
    # suggestion S22: a full disk is not a pulled cable; only errors of reading the port end the run that way
    from gateway_logger.run_store import RunStore

    def full_disk(self, line, rx_time):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(RunStore, "write_serial", full_disk)
    stop = Event()
    port = FakePort([HEARTBEAT], stop)

    with pytest.raises(OSError, match="No space left"):
        main(["--port", "/dev/ttyACM0", "--run-id", RUN_ID, "--out", str(tmp_path)], port=port, stop_event=stop)

    assert "lost during the run" not in capsys.readouterr().err
    assert port.closed is True
    # the run folder is still closed (suggestion S25)
    assert json.loads((tmp_path / RUN_ID / "run.json").read_text(encoding="utf-8"))["end_utc"] is not None
