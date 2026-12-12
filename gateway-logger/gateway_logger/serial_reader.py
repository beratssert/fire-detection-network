"""The pyserial loop, kept thin so the rest of the logger is testable."""

from __future__ import annotations

from collections.abc import Callable

import serial

BAUD_RATE = 115200
READ_TIMEOUT_S = 0.2


class SerialPortLost(OSError):
    """Raised when reading from the serial port fails during a run."""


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

    def flush() -> None:
        if buffer:
            fragment = bytes(buffer)
            buffer.clear()
            on_line(fragment)

    while not should_stop():
        try:
            chunk = port.readline()
        except OSError as error:
            flush()
            raise SerialPortLost(str(error)) from error
        except KeyboardInterrupt:
            flush()
            raise
        if not chunk:
            continue
        buffer.extend(chunk)
        while (index := buffer.find(b"\n")) >= 0:
            line = bytes(buffer[: index + 1])
            del buffer[: index + 1]
            on_line(line)

    flush()
