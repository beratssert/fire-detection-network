"""Decode the 20-byte and 28-byte frames of the LoRa network."""

from __future__ import annotations

import struct
from dataclasses import dataclass

FRAME_LENGTH_WITHOUT_TAG = 20
FRAME_LENGTH_WITH_TAG = 28
VALID_FRAME_LENGTHS = (FRAME_LENGTH_WITHOUT_TAG, FRAME_LENGTH_WITH_TAG)
VALID_MESSAGE_TYPES = (1, 2)

TEMPERATURE_NOT_AVAILABLE = -32768
HUMIDITY_NOT_AVAILABLE = 65535
GAS_RESISTANCE_NOT_AVAILABLE = 4294967295
BATTERY_VOLTAGE_NOT_AVAILABLE = 65535


@dataclass(frozen=True)
class DecodedFrame:
    """The decoded fields of one frame; ``None`` means not decoded or not available."""

    node_id: int | None = None
    hop_count: int | None = None
    epoch: int | None = None
    counter: int | None = None
    msg_type: int | None = None
    alarm_flags: int | None = None
    temperature_c: float | None = None
    humidity_pct: float | None = None
    gas_resistance_ohm: int | None = None
    battery_voltage_v: float | None = None


def evaluate_frame(frame: bytes, auth: str) -> tuple[DecodedFrame, str]:
    """Decode a frame and return it with the rejection reason priority."""
    if len(frame) not in VALID_FRAME_LENGTHS:
        return DecodedFrame(), "length"

    if auth == "bad_tag":
        return _decode_fields(frame), "bad_tag"

    decoded = _decode_fields(frame)
    if auth == "replay":
        return decoded, "replay"
    if decoded.msg_type not in VALID_MESSAGE_TYPES:
        return decoded, "msg_type"
    return decoded, ""


def _decode_fields(frame: bytes) -> DecodedFrame:
    node_id, hop_count, epoch, counter = struct.unpack_from("<HBBI", frame, 0)

    msg_type, alarm_flags, temperature_raw, humidity_raw, gas_raw, battery_raw = struct.unpack_from("<BBhHIH", frame, 8)

    return DecodedFrame(
        node_id=node_id,
        hop_count=hop_count,
        epoch=epoch,
        counter=counter,
        msg_type=msg_type,
        alarm_flags=alarm_flags,
        temperature_c=_scaled(temperature_raw, 0.01, TEMPERATURE_NOT_AVAILABLE),
        humidity_pct=_scaled(humidity_raw, 0.01, HUMIDITY_NOT_AVAILABLE),
        gas_resistance_ohm=None if gas_raw == GAS_RESISTANCE_NOT_AVAILABLE else gas_raw,
        battery_voltage_v=_battery_voltage(battery_raw),
    )


def _scaled(raw: int, factor: float, not_available: int) -> float | None:
    if raw == not_available:
        return None
    return raw * factor


def _battery_voltage(raw: int) -> float | None:
    if raw == BATTERY_VOLTAGE_NOT_AVAILABLE:
        return None
    return raw / 1000.0
