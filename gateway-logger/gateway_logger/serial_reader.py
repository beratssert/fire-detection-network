"""The pyserial loop, kept thin so the rest of the logger is testable."""

from __future__ import annotations

from collections.abc import Callable

import serial

BAUD_RATE = 115200
READ_TIMEOUT_S = 0.2


def open_serial(port: str) -> serial.Serial:
    return serial.Serial(
        port=port,
        baudrate=BAUD_RATE,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
        timeout=READ_TIMEOUT_S,
    )


def read_lines(
    port: serial.Serial,
    should_stop: Callable[[], bool],
    on_line: Callable[[bytes], None],
) -> None:
    buffer = bytearray()
    while not should_stop():
        chunk = port.readline()
        if not chunk:
            continue
        buffer.extend(chunk)
        while (index := buffer.find(b"\n")) >= 0:
            on_line(bytes(buffer[: index + 1]))
            del buffer[: index + 1]

    if buffer:
        on_line(bytes(buffer))
