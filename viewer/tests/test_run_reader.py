import csv
import json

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
        writer = csv.DictWriter(handle, fieldnames=["frame_id", "node_id", "reject_reason"])
        writer.writeheader()
        writer.writerow({"frame_id": "1", "node_id": "1", "reject_reason": ""})
    (tmp_path / "serial.log").write_bytes(b"2026-12-07T10:00:00Z heartbeat\n")

    before = {path.name: path.stat().st_mtime_ns for path in tmp_path.iterdir()}
    run = read_run(tmp_path)
    after = {path.name: path.stat().st_mtime_ns for path in tmp_path.iterdir()}

    assert run.metadata == metadata
    assert run.frames == ({"frame_id": "1", "node_id": "1", "reject_reason": ""},)
    assert run.serial_lines == ("2026-12-07T10:00:00Z heartbeat",)
    assert before == after


def test_incomplete_run_is_readable(tmp_path):
    run = read_run(tmp_path)

    assert run.metadata == {}
    assert run.frames == ()
    assert run.serial_lines == ()
