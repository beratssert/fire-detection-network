"""Write the run folder: serial.log, frames.csv and run.json."""

from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from .config import RunMetadata
from .frame_codec import DecodedFrame
from .timeutil import format_run_time, format_rx_time

FRAMES_COLUMNS = [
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


class RunStore:
    """The three files of one run."""

    def __init__(
        self,
        run_dir: Path,
        *,
        run_id: str,
        metadata: RunMetadata,
        start_utc: datetime,
        logger_version: str | None,
    ) -> None:
        if run_dir.exists():
            raise FileExistsError(f"run folder already exists: {run_dir}")

        run_dir.mkdir(parents=True)
        self.run_dir = run_dir
        self.run_id = run_id
        self._metadata = metadata
        self._logger_version = logger_version
        self._start_utc = start_utc
        self._end_utc: datetime | None = None
        self._next_frame_id = 1
        self._closed = False

        self._serial = None
        self._frames = None
        try:
            self._serial = (run_dir / "serial.log").open("ab")
            self._frames = (run_dir / "frames.csv").open("w", encoding="utf-8", newline="")
            self._frames_writer = csv.writer(self._frames, lineterminator="\n")
            self._frames_writer.writerow(FRAMES_COLUMNS)
            self._frames.flush()
            self._write_run_json()
        except BaseException:
            if self._frames is not None:
                self._frames.close()
            if self._serial is not None:
                self._serial.close()
            shutil.rmtree(run_dir, ignore_errors=True)
            raise

    def write_serial(self, line: bytes, rx_time: datetime) -> None:
        stamp = format_rx_time(rx_time).encode("ascii")
        self._serial.write(stamp + b" " + line + b"\n")
        self._serial.flush()

    def write_frame(
        self,
        *,
        rx_time: datetime,
        rssi: float,
        snr: float,
        auth: str,
        frame_hex: str,
        decoded: DecodedFrame,
        reject_reason: str,
    ) -> None:
        self._frames_writer.writerow(
            [
                self._next_frame_id,
                self.run_id,
                _int(decoded.node_id),
                format_rx_time(rx_time),
                _int(decoded.epoch),
                _int(decoded.counter),
                _int(decoded.msg_type),
                _int(decoded.alarm_flags),
                _int(decoded.hop_count),
                _float(decoded.temperature_c, ".2f"),
                _float(decoded.humidity_pct, ".2f"),
                _int(decoded.gas_resistance_ohm),
                _float(decoded.battery_voltage_v, ".3f"),
                f"{rssi:.1f}",
                f"{snr:.2f}",
                _tag_ok(auth),
                reject_reason,
                frame_hex.lower(),
            ]
        )
        self._frames.flush()
        self._next_frame_id += 1

    def set_firmware_version(self, version: str) -> bool:
        if self._metadata.firmware_version == version:
            return False
        self._metadata = replace(self._metadata, firmware_version=version)
        self._write_run_json()
        return True

    def close(self, end_utc: datetime) -> None:
        if self._closed:
            return
        self._closed = True
        self._end_utc = end_utc
        try:
            self._write_run_json()
        finally:
            self._frames.close()
            self._serial.close()

    def _write_run_json(self) -> None:
        data = {
            "run_id": self.run_id,
            "start_utc": format_run_time(self._start_utc),
            "end_utc": format_run_time(self._end_utc) if self._end_utc is not None else None,
            "site": self._metadata.site,
            "placement": self._metadata.placement,
            "spreading_factor": self._metadata.spreading_factor,
            "bandwidth_khz": self._metadata.bandwidth_khz,
            "coding_rate": self._metadata.coding_rate,
            "tx_power_dbm": self._metadata.tx_power_dbm,
            "distance_m": self._metadata.distance_m,
            "topology": self._metadata.topology,
            "firmware_version": self._metadata.firmware_version,
            "logger_version": self._logger_version,
            "notes": self._metadata.notes,
        }
        path = self.run_dir / "run.json"
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        os.replace(temporary, path)


def current_logger_version() -> str | None:
    repo_root = Path(__file__).resolve().parents[2]
    try:
        result = subprocess.run(
            ["git", "describe", "--always", "--dirty", "--exclude=*"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    version = result.stdout.strip()
    return version or None


def _int(value: int | None) -> str:
    return "" if value is None else str(value)


def _float(value: float | None, spec: str) -> str:
    return "" if value is None else format(value, spec)


def _tag_ok(auth: str) -> str:
    if auth == "none":
        return ""
    return "true" if auth == "ok" else "false"
