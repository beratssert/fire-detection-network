"""Generate the deterministic demo run for the Streamlit run viewer.

Run from the repository root:
    PYTHONPATH=gateway-logger:viewer python viewer/make_demo_run.py
"""

from __future__ import annotations

import shutil
import struct
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from gateway_logger.config import RunMetadata
from gateway_logger.frame_codec import evaluate_frame
from gateway_logger.run_store import RunStore

RUN_ID = "20261205T1430Z_lab_01"
START_UTC = datetime(2026, 12, 5, 14, 30, 0, tzinfo=UTC)
END_UTC = datetime(2026, 12, 5, 15, 0, 10, tzinfo=UTC)

# Default M1 alarm thresholds (firmware/lib/sensors/sensors.h).
TEMP_ALARM_ABOVE_C = 55.0
HUMIDITY_DRY_BELOW_PCT = 20.0
GAS_ALARM_BELOW_OHM = 20000

_FRAME_STRUCT = struct.Struct("<HBBIBBhHIH")


@dataclass(frozen=True)
class _DiagnosticEvent:
    offset_s: int
    line: str


@dataclass(frozen=True)
class _RawFrameEvent:
    offset_s: int
    rssi: float
    snr: float
    raw: bytes


@dataclass(frozen=True)
class _EncodedFrameEvent:
    offset_s: int
    node_id: int
    counter: int
    msg_type: int
    temperature_c: float
    humidity_pct: float
    gas_resistance_ohm: int
    battery_voltage_mv: int
    rssi: float
    snr: float
    hop_count: int = 1
    epoch: int = 1


_Event = _DiagnosticEvent | _RawFrameEvent | _EncodedFrameEvent


def _alarm_flags(temperature_c: float, humidity_pct: float, gas_resistance_ohm: int) -> int:
    flags = 0
    if temperature_c > TEMP_ALARM_ABOVE_C:
        flags |= 1 << 0
    if humidity_pct < HUMIDITY_DRY_BELOW_PCT:
        flags |= 1 << 1
    if gas_resistance_ohm < GAS_ALARM_BELOW_OHM:
        flags |= 1 << 2
    return flags


def _encode_frame(event: _EncodedFrameEvent) -> bytes:
    flags = _alarm_flags(event.temperature_c, event.humidity_pct, event.gas_resistance_ohm)
    return _FRAME_STRUCT.pack(
        event.node_id,
        event.hop_count,
        event.epoch,
        event.counter,
        event.msg_type,
        flags,
        round(event.temperature_c * 100),
        round(event.humidity_pct * 100),
        event.gas_resistance_ohm,
        event.battery_voltage_mv,
    )


def _scenario() -> tuple[_Event, ...]:
    """30-minute bench scenario with heartbeats every 120 s on nodes 1 and 2."""
    return (
        _DiagnosticEvent(0, "# start role=gateway fw=demo"),
        _EncodedFrameEvent(10, 1, 0, 1, 26.0, 46.0, 100000, 3300, -84.0, 7.50),
        _EncodedFrameEvent(20, 2, 0, 1, 28.0, 34.0, 105000, 3250, -92.0, 4.50),
        _EncodedFrameEvent(130, 1, 1, 1, 26.5, 45.5, 99000, 3300, -84.5, 7.25),
        _EncodedFrameEvent(140, 2, 1, 1, 28.5, 31.0, 105000, 3250, -92.5, 4.25),
        _EncodedFrameEvent(250, 1, 2, 1, 27.0, 45.0, 98000, 3300, -85.0, 7.00),
        _EncodedFrameEvent(260, 2, 2, 1, 29.0, 28.0, 104000, 3250, -93.0, 4.00),
        _EncodedFrameEvent(370, 1, 3, 1, 27.5, 44.5, 97000, 3290, -85.5, 6.75),
        _EncodedFrameEvent(380, 2, 3, 1, 29.5, 24.0, 104000, 3250, -92.5, 4.25),
        # Node 1 counter 4 lost at 490 s (CRC error at gateway).
        _DiagnosticEvent(490, "# crc_error rssi=-118.0 snr=-9.75"),
        _EncodedFrameEvent(500, 2, 4, 1, 30.0, 21.0, 103000, 3240, -93.0, 4.00),
        _EncodedFrameEvent(610, 1, 5, 1, 28.0, 44.0, 96000, 3290, -85.0, 7.00),
        # Node 2 enters dry air (humidity < 20 %) from minute 10 to the end.
        _EncodedFrameEvent(620, 2, 5, 1, 30.5, 19.0, 103000, 3240, -93.5, 3.75),
        # Truncated frame rejected with reason "length".
        _RawFrameEvent(700, -104.0, -3.50, b"\x00"),
        _EncodedFrameEvent(730, 1, 6, 1, 29.0, 43.0, 95000, 3290, -85.5, 6.75),
        _EncodedFrameEvent(740, 2, 6, 1, 31.0, 18.0, 102000, 3240, -93.0, 4.00),
        _EncodedFrameEvent(850, 1, 7, 1, 32.0, 40.0, 90000, 3290, -86.0, 6.50),
        _EncodedFrameEvent(860, 2, 7, 1, 31.5, 17.5, 102000, 3240, -93.5, 3.75),
        # Node 1 temperature alarm (62 °C) from minute 15, alarm frames every 60 s; gas joins at minute 16.
        # Regular heartbeats at 970 s and 1090 s follow the alarm frames with the same readings and flags.
        _EncodedFrameEvent(909, 1, 8, 2, 62.0, 30.0, 40000, 3280, -86.5, 6.25),
        _EncodedFrameEvent(969, 1, 9, 2, 64.0, 26.0, 12000, 3280, -87.0, 6.00),
        _EncodedFrameEvent(970, 1, 10, 1, 64.0, 26.0, 12000, 3280, -87.0, 6.00),
        _EncodedFrameEvent(980, 2, 8, 1, 32.0, 17.0, 101000, 3240, -94.0, 3.50),
        _EncodedFrameEvent(1029, 1, 11, 2, 65.0, 25.0, 10000, 3280, -87.5, 5.75),
        _EncodedFrameEvent(1089, 1, 12, 2, 63.0, 27.0, 14000, 3280, -87.0, 6.00),
        _EncodedFrameEvent(1090, 1, 13, 1, 63.0, 27.0, 14000, 3280, -87.0, 6.00),
        _EncodedFrameEvent(1100, 2, 9, 1, 32.0, 16.5, 101000, 3230, -94.0, 3.50),
        _EncodedFrameEvent(1149, 1, 14, 2, 58.0, 31.0, 18000, 3280, -86.5, 6.25),
        # Node 1 returns to normal at minute 20.
        _EncodedFrameEvent(1200, 1, 15, 1, 34.0, 38.0, 75000, 3280, -85.5, 6.75),
        _EncodedFrameEvent(1220, 2, 10, 1, 31.5, 16.5, 101000, 3230, -93.5, 3.75),
        # Frame with reserved message type 3 (rejected with reason "msg_type").
        _EncodedFrameEvent(1260, 1, 16, 3, 32.0, 40.0, 85000, 3280, -85.5, 6.75),
        _EncodedFrameEvent(1320, 1, 17, 1, 30.0, 42.0, 92000, 3280, -85.0, 7.00),
        _EncodedFrameEvent(1340, 2, 11, 1, 31.5, 16.0, 100000, 3230, -93.5, 3.75),
        _EncodedFrameEvent(1440, 1, 18, 1, 28.0, 44.0, 97000, 3280, -85.0, 7.00),
        _EncodedFrameEvent(1460, 2, 12, 1, 31.0, 16.0, 100000, 3230, -93.0, 4.00),
        # Node 2 restarts near minute 25 (counter back to 0, heartbeat at once).
        _EncodedFrameEvent(1510, 2, 0, 1, 31.0, 16.0, 100000, 3230, -93.0, 4.00),
        _EncodedFrameEvent(1560, 1, 19, 1, 27.5, 45.0, 99000, 3270, -84.5, 7.25),
        _EncodedFrameEvent(1630, 2, 1, 1, 30.5, 16.5, 100000, 3230, -92.5, 4.25),
        _EncodedFrameEvent(1680, 1, 20, 1, 27.0, 45.5, 100000, 3270, -84.5, 7.25),
        _EncodedFrameEvent(1750, 2, 2, 1, 30.5, 17.0, 100000, 3220, -92.5, 4.25),
        _EncodedFrameEvent(1800, 1, 21, 1, 27.0, 46.0, 100000, 3270, -84.0, 7.50),
    )


def write_demo_run(out_dir: Path) -> Path:
    """Write the deterministic demo run folder under out_dir and return its path."""
    run_dir = Path(out_dir) / RUN_ID
    if run_dir.exists():
        shutil.rmtree(run_dir)

    metadata = RunMetadata(
        run_id=RUN_ID,
        site="lab",
        spreading_factor=7,
        bandwidth_khz=125,
        coding_rate="4/5",
        tx_power_dbm=14,
        topology="1 -> 0, 2 -> 0",
        firmware_version="demo",
        notes=(
            "Synthetic demo run with a 120 s bench heartbeat: dry air on node 2 from minute 10, "
            "fire alarm on node 1 from minute 15 to 20 (with regular heartbeats continuing during the alarm), "
            "one lost frame, two rejected frames and one restart."
        ),
    )

    store = RunStore(
        run_dir,
        run_id=RUN_ID,
        metadata=metadata,
        start_utc=START_UTC,
        logger_version="demo",
    )
    try:
        for event in _scenario():
            rx_time = START_UTC + timedelta(seconds=event.offset_s)
            if isinstance(event, _DiagnosticEvent):
                store.write_serial(event.line.encode("ascii"), rx_time)
                continue

            raw = event.raw if isinstance(event, _RawFrameEvent) else _encode_frame(event)
            frame_hex = raw.hex()
            line = f"F,{event.rssi:.1f},{event.snr:.2f},none,{frame_hex}"
            store.write_serial(line.encode("ascii"), rx_time)
            decoded, reject_reason = evaluate_frame(raw, "none")
            store.write_frame(
                rx_time=rx_time,
                rssi=event.rssi,
                snr=event.snr,
                auth="none",
                frame_hex=frame_hex,
                decoded=decoded,
                reject_reason=reject_reason,
            )
    finally:
        store.close(END_UTC)

    return run_dir


if __name__ == "__main__":
    demo_runs_dir = Path(__file__).resolve().parent / "demo_runs"
    print(write_demo_run(demo_runs_dir))
