import pytest
from gateway_logger.serial_line import (
    FrameLine,
    classify_line,
    firmware_version_from_diagnostic,
    parse_frame_line,
)

HEARTBEAT = b"F,-87.5,6.25,none,01000101050000000100b40a9411a0860100e40c"


def test_classifies_frame_line():
    assert classify_line(HEARTBEAT) == "frame"


def test_classifies_diagnostic_line():
    assert classify_line(b"# start role=gateway fw=1a2b3c4") == "diagnostic"
    assert classify_line(b"# crc_error rssi=-118.0 snr=-9.75") == "diagnostic"


def test_classifies_everything_else_as_malformed():
    assert classify_line(b"") == "malformed"
    assert classify_line(b"garbage") == "malformed"
    assert classify_line(b"f,-1,0,none,00") == "malformed"


def test_parses_a_frame_line():
    parsed = parse_frame_line(HEARTBEAT)

    assert parsed == FrameLine(
        rssi=-87.5,
        snr=6.25,
        auth="none",
        frame_hex="01000101050000000100b40a9411a0860100e40c",
        frame=bytes.fromhex("01000101050000000100b40a9411a0860100e40c"),
    )


def test_normalizes_the_frame_hex_to_lower_case():
    parsed = parse_frame_line(b"F,-91.0,-2.50,none,01000101060000000204B50A8A11E02E0000E20C")

    assert parsed is not None
    assert parsed.frame_hex == "01000101060000000204b50a8a11e02e0000e20c"
    assert parsed.frame == bytes.fromhex("01000101060000000204b50a8a11e02e0000e20c")


def test_parses_an_empty_frame_line():
    parsed = parse_frame_line(b"F,-120.0,-20.00,none,")

    assert parsed is not None
    assert parsed.frame_hex == ""
    assert parsed.frame == b""


@pytest.mark.parametrize(
    "line",
    [
        b"F,-87.5,6.25,none",
        b"F,-87.5,6.25,none,00,extra",
        b"F,not-a-number,6.25,none,00",
        b"F,-87.5,not-a-number,none,00",
        b"F,-87.5,6.25,unknown,00",
        b"F,-87.5,6.25,none,zz",
        b"F,-87.5,6.25,none,0",
        b"F,-87.5,6.25,none,00\xff",
        b"F,nan,6.25,none,01000101050000000100b40a9411a0860100e40c",
        b"F,-87.5,inf,none,01000101050000000100b40a9411a0860100e40c",
        b"F,1e999,6.25,none,01000101050000000100b40a9411a0860100e40c",
        b"F, 1.5,6.25,none,01000101050000000100b40a9411a0860100e40c",
        b"F,1_0,6.25,none,01000101050000000100b40a9411a0860100e40c",
    ],
)
def test_returns_none_for_malformed_frame_lines(line):
    assert parse_frame_line(line) is None


def test_extracts_firmware_version_from_start_diagnostic():
    assert firmware_version_from_diagnostic(b"# start role=gateway fw=1a2b3c4") == "1a2b3c4"


@pytest.mark.parametrize(
    "line",
    [
        b"# crc_error rssi=-118.0 snr=-9.75",
        b"# overflow dropped=3",
        b"# start role=node fw=1a2b3c4",
        b"# start role=gateway",
        b"F,-87.5,6.25,none,00",
        b"# start role=gateway fw=1a2b3c4 extra",
    ],
)
def test_returns_none_when_a_diagnostic_is_not_a_start_line(line):
    assert firmware_version_from_diagnostic(line) is None
