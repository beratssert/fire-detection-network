from threading import Event

from gateway_logger.serial_reader import open_serial, read_lines


class FakePort:
    def __init__(self, lines, stop_event):
        self.lines = list(lines)
        self.stop_event = stop_event

    def readline(self):
        if self.lines:
            return self.lines.pop(0)
        self.stop_event.set()
        return b""


def test_reads_lines_until_the_stop_event_is_set():
    stop = Event()
    port = FakePort([b"first\n", b"second\n"], stop)
    seen = []

    read_lines(port, stop.is_set, seen.append)

    assert seen == [b"first\n", b"second\n"]


def test_joins_a_line_split_across_reads():
    stop = Event()
    port = FakePort([b"F,-87.5,6.2", b"5,none,00\n"], stop)
    seen = []

    read_lines(port, stop.is_set, seen.append)

    assert seen == [b"F,-87.5,6.25,none,00\n"]


def test_flushes_a_partial_line_when_the_reader_stops():
    stop = Event()
    port = FakePort([b"partial"], stop)
    seen = []

    read_lines(port, stop.is_set, seen.append)

    assert seen == [b"partial"]


def test_open_serial_uses_the_contract_settings(monkeypatch):
    calls = {}

    class FakeSerial:
        def __init__(self, **kwargs):
            calls.update(kwargs)

    monkeypatch.setattr("gateway_logger.serial_reader.serial.Serial", FakeSerial)

    open_serial("fake-port")

    assert calls == {
        "port": "fake-port",
        "baudrate": 115200,
        "bytesize": 8,
        "parity": "N",
        "stopbits": 1,
        "timeout": 0.2,
    }


class FailingPort:
    def __init__(self, chunks, error):
        self.chunks = list(chunks)
        self.error = error

    def readline(self):
        if self.chunks:
            return self.chunks.pop(0)
        raise self.error


def test_a_lost_port_raises_serial_port_lost_after_the_fragment():
    # suggestion S24
    import pytest
    from gateway_logger.serial_reader import SerialPortLost

    seen = []
    with pytest.raises(SerialPortLost) as error:
        read_lines(FailingPort([b"one\n", b"tw"], OSError(5, "Input/output error")), lambda: False, seen.append)

    assert seen == [b"one\n", b"tw"]
    assert isinstance(error.value, OSError)
    assert isinstance(error.value.__cause__, OSError)


def test_ctrl_c_passes_the_fragment_on_and_is_not_a_lost_port():
    import pytest

    seen = []
    with pytest.raises(KeyboardInterrupt):
        read_lines(FailingPort([b"half"], KeyboardInterrupt()), lambda: False, seen.append)

    assert seen == [b"half"]
