"""Generate and validate the run ID of decision D3."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from .timeutil import format_run_stamp

SITES = ("lab", "campus", "forest")
RUN_ID_RE = re.compile(r"\d{8}T\d{4}Z_(lab|campus|forest)_\d{2}\Z", re.ASCII)


def validate_run_id(run_id: str) -> None:
    if not RUN_ID_RE.fullmatch(run_id):
        raise ValueError(f"invalid run ID: {run_id!r}")


def generate_run_id(start: datetime, site: str, out_dir: Path) -> str:
    if site not in SITES:
        raise ValueError(f"unknown site: {site!r}")

    prefix = f"{format_run_stamp(start)}_{site}_"
    used = _used_numbers(out_dir, prefix)
    number = max(used, default=0) + 1
    if number > 99:
        raise ValueError(f"no free run number for {prefix}01..99")
    return f"{prefix}{number:02d}"


def _used_numbers(out_dir: Path, prefix: str) -> list[int]:
    if not out_dir.is_dir():
        return []

    numbers = []
    for child in out_dir.iterdir():
        if not child.is_dir() or not child.name.startswith(prefix):
            continue
        suffix = child.name[len(prefix) :]
        if len(suffix) == 2 and suffix.isascii() and suffix.isdigit():
            numbers.append(int(suffix))
    return numbers
