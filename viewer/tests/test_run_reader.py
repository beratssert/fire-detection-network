import csv
import json
from pathlib import Path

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


def test_frames_csv_requires_exact_logger_header(tmp_path):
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
