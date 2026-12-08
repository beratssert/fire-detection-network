"""Read frame-logger run folders without modifying or locking them."""

from __future__ import annotations

import csv
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

FRAME_COLUMNS: tuple[str, ...] = (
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
)

_UTC_TIMESTAMP_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z")


@dataclass(frozen=True)
class Frame:
    frame_id: int
    node_id: int | None
    rx_time: datetime
    epoch: int | None
    counter: int | None
    msg_type: int | None
    alarm_flags: int | None
    hop_count: int | None
    temperature: float | None
    humidity: float | None
    gas_resistance: int | None
    battery_voltage: float | None
    rssi: float | None
    snr: float | None
    tag_ok: bool | None
    reject_reason: str | None
    raw_frame: str

    @property
    def accepted(self) -> bool:
        return self.reject_reason is None


@dataclass(frozen=True)
class SerialLine:
    rx_time: datetime | None
    text: str


@dataclass(frozen=True)
class Run:
    run_dir: Path
    run_id: str
    info: dict[str, Any]
    frames: tuple[Frame, ...]
    serial: tuple[SerialLine, ...]
    finished: bool
    warnings: tuple[str, ...]


def parse_utc(text: str) -> datetime:
    """Parse an ISO 8601 UTC timestamp ending in 'Z' into a timezone-aware datetime."""
    if not _UTC_TIMESTAMP_RE.fullmatch(text):
        raise ValueError(f"invalid UTC timestamp: {text!r}")
    return datetime.fromisoformat(text)


def read_run(run_dir: Path) -> Run:
    """Read run.json, frames.csv and serial.log from a run folder, tolerating live writes."""
    run_dir = Path(run_dir)
    if not run_dir.is_dir():
        reason = f"run folder does not exist: {run_dir}" if not run_dir.exists() else f"not a folder: {run_dir}"
        return Run(
            run_dir=run_dir,
            run_id=run_dir.name,
            info={},
            frames=(),
            serial=(),
            finished=False,
            warnings=(reason,),
        )

    warnings: list[str] = []
    info = _read_run_json(run_dir / "run.json", warnings)
    frames = _read_frames_csv(run_dir / "frames.csv", warnings)
    serial = _read_serial_log(run_dir / "serial.log", warnings)

    raw_run_id = info.get("run_id")
    run_id = raw_run_id if isinstance(raw_run_id, str) and raw_run_id else run_dir.name
    finished = info.get("end_utc") is not None

    return Run(
        run_dir=run_dir,
        run_id=run_id,
        info=info,
        frames=frames,
        serial=serial,
        finished=finished,
        warnings=tuple(warnings),
    )


def list_runs(runs_dir: Path) -> list[Path]:
    """Return sub-folders containing run.json or frames.csv, newest run ID first."""
    runs_dir = Path(runs_dir)
    if not runs_dir.is_dir():
        return []
    try:
        entries = list(runs_dir.iterdir())
    except OSError:
        return []

    runs = [
        entry
        for entry in entries
        if entry.is_dir() and ((entry / "run.json").is_file() or (entry / "frames.csv").is_file())
    ]
    runs.sort(key=lambda path: path.name, reverse=True)
    return runs


def _read_run_json(path: Path, warnings: list[str]) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        warnings.append("run.json is missing")
        return {}
    except (OSError, UnicodeDecodeError) as exc:
        warnings.append(f"run.json could not be read: {exc}")
        return {}
    except json.JSONDecodeError as exc:
        warnings.append(f"run.json is not valid JSON: {exc}")
        return {}

    if not isinstance(data, dict):
        warnings.append("run.json does not contain a JSON object")
        return {}
    return data


def _read_complete_lines(path: Path, *, errors: str = "strict") -> list[str]:
    with path.open("r", encoding="utf-8", errors=errors, newline="\n") as handle:
        lines = handle.readlines()
    if lines and not lines[-1].endswith("\n"):
        lines.pop()
    return [line.removesuffix("\n").removesuffix("\r") for line in lines]


def _read_frames_csv(path: Path, warnings: list[str]) -> tuple[Frame, ...]:
    try:
        lines = _read_complete_lines(path)
    except FileNotFoundError:
        warnings.append("frames.csv is missing")
        return ()
    except (OSError, UnicodeDecodeError) as exc:
        warnings.append(f"frames.csv could not be read: {exc}")
        return ()

    if not lines:
        return ()

    try:
        header = next(csv.reader([lines[0]]), [])
    except csv.Error as exc:
        warnings.append(f"frames.csv header could not be parsed: {exc}")
        return ()

    if tuple(header) != FRAME_COLUMNS:
        warnings.append("frames.csv has an unexpected header")
        return ()

    frames: list[Frame] = []
    for line_no, line in enumerate(lines[1:], start=2):
        try:
            row = next(csv.reader([line]), [])
        except csv.Error as exc:
            warnings.append(f"frames.csv line {line_no}: {exc}")
            continue

        if len(row) != len(FRAME_COLUMNS):
            label = f"line {line_no} (frame_id={row[0]})" if row and row[0] else f"line {line_no}"
            warnings.append(f"frames.csv {label}: expected {len(FRAME_COLUMNS)} fields, got {len(row)}")
            continue

        try:
            frames.append(_parse_frame_row(row))
        except ValueError as exc:
            label = f"line {line_no} (frame_id={row[0]})" if row[0] else f"line {line_no}"
            warnings.append(f"frames.csv {label}: {exc}")

    return tuple(frames)


def _parse_frame_row(row: list[str]) -> Frame:
    (
        frame_id_raw,
        _run_id_raw,
        node_id_raw,
        rx_time_raw,
        epoch_raw,
        counter_raw,
        msg_type_raw,
        alarm_flags_raw,
        hop_count_raw,
        temperature_raw,
        humidity_raw,
        gas_resistance_raw,
        battery_voltage_raw,
        rssi_raw,
        snr_raw,
        tag_ok_raw,
        reject_reason_raw,
        raw_frame,
    ) = row

    try:
        frame_id = int(frame_id_raw)
    except ValueError as exc:
        raise ValueError(f"invalid frame_id: {frame_id_raw!r}") from exc

    try:
        rx_time = parse_utc(rx_time_raw)
    except ValueError as exc:
        raise ValueError(f"invalid rx_time: {rx_time_raw!r}") from exc

    return Frame(
        frame_id=frame_id,
        node_id=_parse_optional_int(node_id_raw, "node_id"),
        rx_time=rx_time,
        epoch=_parse_optional_int(epoch_raw, "epoch"),
        counter=_parse_optional_int(counter_raw, "counter"),
        msg_type=_parse_optional_int(msg_type_raw, "msg_type"),
        alarm_flags=_parse_optional_int(alarm_flags_raw, "alarm_flags"),
        hop_count=_parse_optional_int(hop_count_raw, "hop_count"),
        temperature=_parse_optional_float(temperature_raw, "temperature"),
        humidity=_parse_optional_float(humidity_raw, "humidity"),
        gas_resistance=_parse_optional_int(gas_resistance_raw, "gas_resistance"),
        battery_voltage=_parse_optional_float(battery_voltage_raw, "battery_voltage"),
        rssi=_parse_optional_float(rssi_raw, "rssi"),
        snr=_parse_optional_float(snr_raw, "snr"),
        tag_ok=_parse_optional_bool(tag_ok_raw, "tag_ok"),
        reject_reason=reject_reason_raw or None,
        raw_frame=raw_frame,
    )


def _parse_optional_int(value: str, field_name: str) -> int | None:
    if value == "":
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"invalid {field_name}: {value!r}") from exc


def _parse_optional_float(value: str, field_name: str) -> float | None:
    if value == "":
        return None
    try:
        parsed = float(value)
    except ValueError as exc:
        raise ValueError(f"invalid {field_name}: {value!r}") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"invalid {field_name}: {value!r}")
    return parsed


def _parse_optional_bool(value: str, field_name: str) -> bool | None:
    if value == "":
        return None
    if value == "true":
        return True
    if value == "false":
        return False
    raise ValueError(f"invalid {field_name}: {value!r}")


def _read_serial_log(path: Path, warnings: list[str]) -> tuple[SerialLine, ...]:
    try:
        lines = _read_complete_lines(path, errors="replace")
    except FileNotFoundError:
        warnings.append("serial.log is missing")
        return ()
    except OSError as exc:
        warnings.append(f"serial.log could not be read: {exc}")
        return ()

    result: list[SerialLine] = []
    for line in lines:
        head, sep, rest = line.partition(" ")
        if sep:
            try:
                rx_time = parse_utc(head)
            except ValueError:
                result.append(SerialLine(rx_time=None, text=line))
            else:
                result.append(SerialLine(rx_time=rx_time, text=rest))
        else:
            result.append(SerialLine(rx_time=None, text=line))
    return tuple(result)
