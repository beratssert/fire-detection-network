"""Read run folders without modifying raw measurement files."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RunData:
    metadata: dict
    frames: tuple[dict[str, str], ...]
    serial_lines: tuple[str, ...]


def list_run_directories(runs_dir: Path) -> list[Path]:
    if not runs_dir.is_dir():
        return []
    return sorted((path for path in runs_dir.iterdir() if path.is_dir()), key=lambda path: path.name, reverse=True)


def read_run(run_dir: Path) -> RunData:
    """Read run metadata, frame rows and recent serial lines.

    Missing files are handled as incomplete live runs. The raw files are never written.
    """
    run_dir = run_dir.resolve()
    metadata = _read_metadata(run_dir / "run.json")
    frames = _read_frames(run_dir / "frames.csv")
    serial_lines = _read_serial_tail(run_dir / "serial.log")
    return RunData(metadata=metadata, frames=frames, serial_lines=serial_lines)


def _read_metadata(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_frames(path: Path) -> tuple[dict[str, str], ...]:
    if not path.is_file():
        return ()
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            return tuple(dict(row) for row in csv.DictReader(handle))
    except (OSError, UnicodeDecodeError, csv.Error):
        return ()


def _read_serial_tail(path: Path, limit: int = 100) -> tuple[str, ...]:
    if not path.is_file():
        return ()
    try:
        lines = path.read_bytes().splitlines()
    except OSError:
        return ()
    return tuple(line.decode("utf-8", errors="replace") for line in lines[-limit:])
