"""Parse the text lines that the gateway sends over USB serial."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

FRAME_PREFIX = b"F,"
DIAGNOSTIC_PREFIX = b"#"

VALID_AUTH_RESULTS = frozenset({"none", "ok", "bad_tag", "replay"})
_HEX_RE = re.compile(r"[0-9a-fA-F]*\Z")
_FLOAT_RE = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\Z")
_START_DIAGNOSTIC_RE = re.compile(r"# start role=gateway fw=(\S+)")
_ASCII = "ascii"


@dataclass(frozen=True)
class FrameLine:
    """The fields of one ``F,<rssi>,<snr>,<auth>,<frame>`` line."""

    rssi: float
    snr: float
    auth: str
    frame_hex: str
    frame: bytes


def classify_line(line: bytes) -> str:
    """Return ``frame``, ``diagnostic`` or ``malformed`` for one raw line."""
    if line.startswith(FRAME_PREFIX):
        return "frame"
    if line.startswith(DIAGNOSTIC_PREFIX):
        return "diagnostic"
    return "malformed"


def parse_frame_line(line: bytes) -> FrameLine | None:
    """Parse one frame line; return ``None`` when it is malformed."""
    try:
        text = line.decode(_ASCII)
    except UnicodeDecodeError:
        return None

    fields = text.split(",")
    if len(fields) != 5:
        return None

    _, rssi_text, snr_text, auth, frame_hex = fields
    if not _FLOAT_RE.fullmatch(rssi_text) or not _FLOAT_RE.fullmatch(snr_text):
        return None

    rssi = float(rssi_text)
    snr = float(snr_text)
    if not math.isfinite(rssi) or not math.isfinite(snr):
        return None

    if auth not in VALID_AUTH_RESULTS:
        return None
    if not _HEX_RE.fullmatch(frame_hex) or len(frame_hex) % 2 != 0:
        return None

    normalized_hex = frame_hex.lower()
    return FrameLine(
        rssi=rssi,
        snr=snr,
        auth=auth,
        frame_hex=normalized_hex,
        frame=bytes.fromhex(normalized_hex),
    )


def firmware_version_from_diagnostic(line: bytes) -> str | None:
    """Return the firmware version of a gateway start line, otherwise ``None``."""
    try:
        text = line.decode(_ASCII)
    except UnicodeDecodeError:
        return None

    match = _START_DIAGNOSTIC_RE.fullmatch(text)
    return match.group(1) if match else None


def firmware_version_warning(version: str) -> str | None:
    """Return why a gateway firmware version is not one commit, or ``None`` if it is.

    The firmware writes ``git describe --always --dirty --exclude=*`` into its start line
    (docs/serial-protocol.md): ``<hash>-dirty`` for a build with uncommitted changes and ``unknown``
    for a build without git. Neither identifies the code that ran, so such a run is not a measurement
    (firmware/README.md, *Which commit is flashed*).
    """
    if version.endswith("-dirty"):
        reason = "was built with uncommitted changes"
    elif version == "unknown":
        reason = "was built without git"
    else:
        return None
    return (
        f"gateway firmware {version!r} {reason}; this run is not for a measurement "
        "(firmware/README.md, Which commit is flashed)"
    )
