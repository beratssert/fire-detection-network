#!/usr/bin/env python3
"""Fake gateway: opens a virtual serial port and sends the lines of a script file to the program that opens it.

Usage: python3 fake_gateway.py [--repeat] FILE

Script file, one command per line:
  ; text       comment; empty lines are ignored too
  send TEXT    TEXT followed by \\n
  crlf TEXT    TEXT followed by \\r\\n
  part TEXT    TEXT without a line ending
  hex BYTES    raw bytes in hex, e.g. "hex ff fe 80 0a"; no line ending is added
  wait SECS    pause
TEXT is everything after the first space, sent byte for byte.
"""

import argparse
import datetime
import os
import sys
import time

SETTLE_S = 1.0  # a serial program discards its input while it opens the port, so wait before the first byte
GAP_S = 0.1  # pause after every line
POLL_S = 0.05


class Disconnected(Exception):
    pass


def parse(path):
    """Returns a list of ("data", bytes) and ("wait", seconds). Stops the program if the file has an error."""
    steps = []
    with open(path, "rb") as f:
        rows = f.read().split(b"\n")
    for number, row in enumerate(rows, 1):
        if row.strip() == b"" or row.startswith(b";"):
            continue
        command, _, text = row.partition(b" ")
        try:
            if command == b"send":
                steps.append(("data", text + b"\n"))
            elif command == b"crlf":
                steps.append(("data", text + b"\r\n"))
            elif command == b"part":
                steps.append(("data", text))
            elif command == b"hex":
                steps.append(("data", bytes.fromhex(text.decode("ascii"))))
            elif command == b"wait":
                steps.append(("wait", float(text)))
            else:
                raise ValueError("unknown command")
        except ValueError as error:
            sys.exit(f"{path}:{number}: {error}: {row!r}")
    return steps


def log(text):
    now = datetime.datetime.now(datetime.UTC)
    print(f"{now:%H:%M:%S}.{now.microsecond // 1000:03d}Z  {text}", flush=True)


class Port:
    """Master side of a pseudo-terminal. Reading it gives end of file as long as no program has the other side open."""

    def __init__(self):
        self.fd, other_side = os.openpty()
        self.name = os.ttyname(other_side)
        os.close(other_side)
        os.set_blocking(self.fd, False)

    def connected(self):
        try:
            return os.read(self.fd, 4096) != b""  # anything the other side sends is discarded
        except BlockingIOError:
            return True
        except OSError:
            return False

    def wait_for(self, connected):
        while self.connected() != connected:
            time.sleep(POLL_S)

    def pause(self, seconds):
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            self.check()
            time.sleep(min(POLL_S, left))

    def check(self):
        if not self.connected():
            raise Disconnected

    def write(self, data):
        while data:
            self.check()
            try:
                data = data[os.write(self.fd, data) :]
            except BlockingIOError:
                time.sleep(POLL_S)
            except OSError:
                raise Disconnected from None


def send_all(port, steps):
    sent = 0
    for number, (kind, value) in enumerate(steps, 1):
        if kind == "wait":
            log(f"step {number}/{len(steps)}: waiting {value:g} s")
            port.pause(value)
        else:
            port.write(value)
            sent += len(value)
            log(f"step {number}/{len(steps)}: sent {len(value):3d} bytes  {value!r}")
            port.pause(GAP_S)
    return sent


def main():
    parser = argparse.ArgumentParser(description="Fake gateway on a virtual serial port")
    parser.add_argument("file", help="script file")
    parser.add_argument("--repeat", action="store_true", help="send the file again at every new connection")
    args = parser.parse_args()

    steps = parse(args.file)
    port = Port()
    print(f"\nexport GW={port.name}\n", flush=True)
    log(f"{args.file}: {len(steps)} steps. Waiting for the logger to open {port.name} (Ctrl+C: quit)")
    while True:
        port.wait_for(connected=True)
        log("connected")
        try:
            port.pause(SETTLE_S)
            sent = send_all(port, steps)
            log(f"FINISHED: all {len(steps)} steps, {sent} bytes. The port stays open; Ctrl+C: quit")
        except Disconnected:
            log("INTERRUPTED: the logger closed the port before the end of the file")
        port.wait_for(connected=False)
        log("logger disconnected" + (", waiting for the next connection" if args.repeat else "; Ctrl+C: quit"))
        while not args.repeat:
            time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
