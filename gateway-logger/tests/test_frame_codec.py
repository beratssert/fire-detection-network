import struct

import pytest
from gateway_logger.frame_codec import evaluate_frame

HEARTBEAT_HEX = "01000101050000000100b40a9411a0860100e40c"
ALARM_HEX = "01000101060000000204b50a8a11e02e0000e20c"


def build_frame(
    *,
    node_id=1,
    hop_count=1,
    epoch=1,
    counter=5,
    msg_type=1,
    alarm_flags=0,
    temperature_raw=2740,
    humidity_raw=4500,
    gas_raw=100000,
    battery_raw=3300,
    tag=b"",
):
    header = struct.pack("<HBBI", node_id, hop_count, epoch, counter)
    data = struct.pack(
        "<BBhHIH",
        msg_type,
        alarm_flags,
        temperature_raw,
        humidity_raw,
        gas_raw,
        battery_raw,
    )
    return header + data + tag


def test_decodes_the_heartbeat_example():
    decoded, reason = evaluate_frame(bytes.fromhex(HEARTBEAT_HEX), "none")

    assert reason == ""
    assert decoded.node_id == 1
    assert decoded.hop_count == 1
    assert decoded.epoch == 1
    assert decoded.counter == 5
    assert decoded.msg_type == 1
    assert decoded.alarm_flags == 0
    assert decoded.temperature_c == pytest.approx(27.40)
    assert decoded.humidity_pct == pytest.approx(45.00)
    assert decoded.gas_resistance_ohm == 100000
    assert decoded.battery_voltage_v == pytest.approx(3.300)


def test_decodes_the_alarm_example():
    decoded, reason = evaluate_frame(bytes.fromhex(ALARM_HEX), "none")

    assert reason == ""
    assert decoded.node_id == 1
    assert decoded.hop_count == 1
    assert decoded.epoch == 1
    assert decoded.counter == 6
    assert decoded.msg_type == 2
    assert decoded.alarm_flags == 4
    assert decoded.temperature_c == pytest.approx(27.41)
    assert decoded.humidity_pct == pytest.approx(44.90)
    assert decoded.gas_resistance_ohm == 12000
    assert decoded.battery_voltage_v == pytest.approx(3.298)


def test_accepts_a_frame_with_the_eight_byte_tag():
    frame = build_frame(tag=b"\x00" * 8)

    decoded, reason = evaluate_frame(frame, "ok")

    assert reason == ""
    assert decoded.temperature_c == pytest.approx(27.40)
    assert decoded.gas_resistance_ohm == 100000


@pytest.mark.parametrize(
    "auth,expected_reason,expected_msg_type",
    [("bad_tag", "bad_tag", 255), ("replay", "replay", 255)],
)
def test_authentication_rejection_precedes_unknown_message_type(auth, expected_reason, expected_msg_type):
    decoded, reason = evaluate_frame(build_frame(msg_type=255), auth)

    assert reason == expected_reason
    assert decoded.msg_type == expected_msg_type


def test_length_rejection_precedes_authentication_rejection():
    decoded, reason = evaluate_frame(b"short", "bad_tag")

    assert reason == "length"
    assert decoded.msg_type is None


@pytest.mark.parametrize(
    "field,raw,attribute",
    [
        ("temperature", -32768, "temperature_c"),
        ("humidity", 65535, "humidity_pct"),
        ("gas", 4294967295, "gas_resistance_ohm"),
        ("battery", 65535, "battery_voltage_v"),
    ],
)
def test_turns_the_not_available_values_into_none(field, raw, attribute):
    kwargs = {f"{field}_raw": raw} if field != "gas" else {"gas_raw": raw}
    frame = build_frame(**kwargs)

    decoded, reason = evaluate_frame(frame, "none")

    assert reason == ""
    assert getattr(decoded, attribute) is None


def test_decodes_little_endian_multi_byte_fields():
    frame = build_frame(node_id=0x1234, counter=0x01020304, gas_raw=0x05060708)

    decoded, reason = evaluate_frame(frame, "none")

    assert reason == ""
    assert decoded.node_id == 0x1234
    assert decoded.counter == 0x01020304
    assert decoded.gas_resistance_ohm == 0x05060708
