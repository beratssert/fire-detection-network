import csv
import json
from pathlib import Path

import pytest
from gateway_logger.run_store import FRAMES_COLUMNS

from viewer.viewer.run_reader import list_run_directories, read_run


def test_lists_run_directories_most_recent_name_first(tmp_path):
    (tmp_path / "run_b").mkdir()
    (tmp_path / "run_a").mkdir()
    (tmp_path / "notes.txt").write_text("not a run", encoding="utf-8")

    assert list_run_directories(tmp_path) == [tmp_path / "run_b", tmp_path / "run_a"]


def test_read_run_reads_without_writing(tmp_path):
    metadata = {"run_id": "20261207T1000Z_lab_01", "topology": "1 -> 0"}
    (tmp_path / "run.json").write_text(json.dumps(metadata), encoding="utf-8")
    with (tmp_path / "frames.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FRAMES_COLUMNS)
        writer.writeheader()
        writer.writerow({"frame_id": "1", "node_id": "1", "reject_reason": ""})
    (tmp_path / "serial.log").write_bytes(b"2026-12-07T10:00:00Z heartbeat\n")

    before = {path.name: path.stat().st_mtime_ns for path in tmp_path.iterdir()}
    run = read_run(tmp_path)
    after = {path.name: path.stat().st_mtime_ns for path in tmp_path.iterdir()}

    assert run.metadata == metadata
    assert run.frames == ({**dict.fromkeys(FRAMES_COLUMNS, ""), "frame_id": "1", "node_id": "1", "reject_reason": ""},)
    assert run.serial_lines == ("2026-12-07T10:00:00Z heartbeat",)
    assert before == after


def test_incomplete_run_is_readable(tmp_path):
    run = read_run(tmp_path)

    assert run.metadata == {}
    assert run.frames == ()
    assert run.serial_lines == ()


def test_committed_demo_run_is_readable():
    demo_dir = Path(__file__).resolve().parents[1] / "demo_run"

    before = {path.name: path.stat().st_mtime_ns for path in demo_dir.iterdir()}
    run = read_run(demo_dir)
    after = {path.name: path.stat().st_mtime_ns for path in demo_dir.iterdir()}

    assert run.metadata["topology"] == "2 -> 1 -> 0"
    assert len(run.frames) == 5
    assert len(run.serial_lines) == 5
    assert before == after


def test_frames_csv_requires_logger_columns_in_contract_order(tmp_path):
    (tmp_path / "frames.csv").write_text("frame_id,node_id\n1,2\n", encoding="utf-8")

    assert read_run(tmp_path).frames == ()


def test_partial_live_row_is_skipped(tmp_path):
    header = ",".join(FRAMES_COLUMNS)
    partial_row = ",".join(["1"] * (len(FRAMES_COLUMNS) - 1))
    (tmp_path / "frames.csv").write_text(header + "\n" + partial_row + "\n", encoding="utf-8")

    assert read_run(tmp_path).frames == ()


def test_demo_serial_frames_match_logger_parser():
    from gateway_logger.frame_codec import evaluate_frame
    from gateway_logger.serial_line import parse_frame_line

    serial_path = Path(__file__).resolve().parents[1] / "demo_run" / "serial.log"
    lines = serial_path.read_bytes().splitlines()

    results = []
    for stamped_line in lines:
        raw = stamped_line.split(b" ", 1)[1]
        frame = parse_frame_line(raw)
        if frame is None:
            results.append(None)
        else:
            results.append(evaluate_frame(frame.frame, frame.auth)[1])

    assert results == ["", "", "", "", "length"]


def test_missing_directories_are_skipped(tmp_path):
    (tmp_path / "run_a").mkdir()
    (tmp_path / "run_b").mkdir()
    (tmp_path / "notes.txt").write_text("not a run", encoding="utf-8")

    assert list_run_directories(tmp_path) == [tmp_path / "run_b", tmp_path / "run_a"]


def test_malformed_metadata_is_skipped(tmp_path):
    (tmp_path / "run_a").mkdir()
    (tmp_path / "run_a" / "run.json").write_text("not a json", encoding="utf-8")

    run = read_run(tmp_path / "run_a")

    assert run.metadata == {}
    assert run.frames == ()
    assert run.serial_lines == ()


def test_extra_csv_columns_are_ignored(tmp_path):
    metadata = {"run_id": "20261207T1000Z_lab_01", "topology": "1 -> 0"}
    (tmp_path / "run.json").write_text(json.dumps(metadata), encoding="utf-8")
    with (tmp_path / "frames.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FRAMES_COLUMNS + ["extra_column"])
        writer.writeheader()
        writer.writerow({"frame_id": "1", "node_id": "1", "reject_reason": "", "extra_column": "ignore"})
    (tmp_path / "serial.log").write_bytes(b"2026-12-07T10:00:00Z heartbeat\n")

    run = read_run(tmp_path)

    assert run.metadata == metadata
    assert run.frames == ({**dict.fromkeys(FRAMES_COLUMNS, ""), "frame_id": "1", "node_id": "1", "reject_reason": ""},)
    assert run.serial_lines == ("2026-12-07T10:00:00Z heartbeat",)


def test_invalid_utf8_is_skipped(tmp_path):
    metadata = {"run_id": "20261207T1000Z_lab_01", "topology": "1 -> 0"}
    (tmp_path / "run.json").write_text(json.dumps(metadata), encoding="utf-8")
    with (tmp_path / "frames.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FRAMES_COLUMNS)
        writer.writeheader()
        writer.writerow({"frame_id": "1", "node_id": "1", "reject_reason": ""})
    (tmp_path / "serial.log").write_bytes(b"2026-12-07T10:00:00Z heartbeat\n")
    (tmp_path / "invalid_utf8.txt").write_bytes(b"\x80\x81\x82")

    run = read_run(tmp_path)

    assert run.metadata == metadata
    assert run.frames == ({**dict.fromkeys(FRAMES_COLUMNS, ""), "frame_id": "1", "node_id": "1", "reject_reason": ""},)
    assert run.serial_lines == ("2026-12-07T10:00:00Z heartbeat",)


def test_serial_tail_behavior(tmp_path):
    metadata = {"run_id": "20261207T1000Z_lab_01", "topology": "1 -> 0"}
    (tmp_path / "run.json").write_text(json.dumps(metadata), encoding="utf-8")
    with (tmp_path / "frames.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FRAMES_COLUMNS)
        writer.writeheader()
        writer.writerow({"frame_id": "1", "node_id": "1", "reject_reason": ""})
    (tmp_path / "serial.log").write_bytes(b"2026-12-07T10:00:00Z heartbeat\n")
    with (tmp_path / "serial.log").open("ab") as handle:
        handle.write(b"2026-12-07T10:00:01Z heartbeat\n")

    run = read_run(tmp_path)

    assert run.metadata == metadata
    assert run.frames == ({**dict.fromkeys(FRAMES_COLUMNS, ""), "frame_id": "1", "node_id": "1", "reject_reason": ""},)
    assert run.serial_lines == ("2026-12-07T10:00:00Z heartbeat", "2026-12-07T10:00:01Z heartbeat")


def test_missing_runs_directory_returns_no_runs(tmp_path):
    assert list_run_directories(tmp_path / "missing") == []


@pytest.mark.parametrize("metadata_text", ["{", "[]"])
def test_invalid_or_non_object_metadata_is_ignored(tmp_path, metadata_text):
    (tmp_path / "run.json").write_text(metadata_text, encoding="utf-8")

    assert read_run(tmp_path).metadata == {}


def test_csv_with_extra_field_is_skipped(tmp_path):
    header = ",".join(FRAMES_COLUMNS)
    row = ",".join(["value"] * (len(FRAMES_COLUMNS) + 1))
    (tmp_path / "frames.csv").write_text(header + "\n" + row + "\n", encoding="utf-8")

    assert read_run(tmp_path).frames == ()


def test_invalid_utf8_is_tolerated_by_each_reader(tmp_path):
    (tmp_path / "run.json").write_bytes(b"\xff")
    (tmp_path / "frames.csv").write_bytes(b"\xff")
    (tmp_path / "serial.log").write_bytes(b"first\n\xff\n")

    run = read_run(tmp_path)

    assert run.metadata == {}
    assert run.frames == ()
    assert run.serial_lines == ("first", "\ufffd")


def test_serial_log_is_limited_to_the_latest_hundred_lines(tmp_path):
    path = tmp_path / "serial.log"
    path.write_text("".join(f"line-{index}\n" for index in range(105)), encoding="utf-8")

    run = read_run(tmp_path)

    assert len(run.serial_lines) == 100
    assert run.serial_lines[0] == "line-5"
    assert run.serial_lines[-1] == "line-104"
