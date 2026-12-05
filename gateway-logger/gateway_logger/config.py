"""Read the run metadata file and merge it with the command line."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from .run_id import SITES, validate_run_id

PLACEMENTS = ("trunk_2.5m", "ground")
FIELDS = (
    "run_id",
    "site",
    "placement",
    "spreading_factor",
    "bandwidth_khz",
    "coding_rate",
    "tx_power_dbm",
    "distance_m",
    "topology",
    "firmware_version",
    "notes",
)
CONFIG_KEYS = frozenset(FIELDS)


@dataclass(frozen=True)
class RunMetadata:
    run_id: str | None = None
    site: str | None = None
    placement: str | None = None
    spreading_factor: int | None = None
    bandwidth_khz: int | None = None
    coding_rate: str | None = None
    tx_power_dbm: int | None = None
    distance_m: float | None = None
    topology: str | None = None
    firmware_version: str | None = None
    notes: str | None = None


def load_config(path: Path) -> dict:
    try:
        config_path = path.resolve(strict=True)
        text = config_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        detail = getattr(error, "strerror", None) or str(error)
        raise ValueError(f"cannot read config file {path}: {detail}") from error

    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("the run metadata must be a JSON object")

    unknown = set(data) - CONFIG_KEYS
    if unknown:
        names = ", ".join(sorted(unknown))
        raise ValueError(f"unknown run metadata key(s): {names}")

    validate_values(data)
    return data


def resolve_metadata(config: dict, cli: dict) -> RunMetadata:
    values = {}
    for field in FIELDS:
        cli_value = cli.get(field)
        values[field] = cli_value if cli_value is not None else config.get(field)
    validate_values(values)
    return RunMetadata(**values)


def validate_values(values: dict) -> None:
    _validate_choice(values, "site", SITES)
    _validate_choice(values, "placement", PLACEMENTS)

    _validate_int(values, "spreading_factor", minimum=7, maximum=12)
    _validate_int(values, "bandwidth_khz", minimum=1)
    _validate_int(values, "tx_power_dbm")

    if (value := values.get("coding_rate")) is not None and (not isinstance(value, str) or not value):
        raise ValueError("coding_rate must be a non-empty string")
    if values.get("run_id") is not None:
        if not isinstance(values["run_id"], str):
            raise ValueError("run_id must be a string")
        validate_run_id(values["run_id"])
    _validate_number(values, "distance_m", minimum=0)
    for field in ("topology", "firmware_version", "notes"):
        value = values.get(field)
        if value is not None and not isinstance(value, str):
            raise ValueError(f"{field} must be a string")


def _validate_choice(values: dict, field: str, choices: tuple[str, ...]) -> None:
    value = values.get(field)
    if value is not None and value not in choices:
        raise ValueError(f"{field} must be one of {', '.join(choices)}")


def _validate_int(values: dict, field: str, *, minimum: int | None = None, maximum: int | None = None) -> None:
    value = values.get(field)
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field} must be an integer")
    if minimum is not None and value < minimum:
        raise ValueError(f"{field} must be at least {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{field} must be at most {maximum}")


def _validate_number(values: dict, field: str, *, minimum: float | None = None) -> None:
    value = values.get(field)
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{field} must be a number")
    if not math.isfinite(value):
        raise ValueError(f"{field} must be a finite number")
    if minimum is not None and value < minimum:
        raise ValueError(f"{field} must be at least {minimum}")
