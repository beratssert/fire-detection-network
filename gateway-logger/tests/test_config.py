import json
from pathlib import Path

import pytest
from gateway_logger.config import RunMetadata, load_config, resolve_metadata


def write_config(tmp_path, data):
    path = tmp_path / "run.meta.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_loads_a_valid_config(tmp_path):
    path = write_config(
        tmp_path,
        {
            "site": "lab",
            "placement": "ground",
            "spreading_factor": 7,
            "bandwidth_khz": 125,
            "coding_rate": "4/5",
            "tx_power_dbm": 14,
            "distance_m": None,
            "topology": "1 -> 0",
            "firmware_version": None,
            "notes": "bench",
        },
    )

    data = load_config(path)

    assert data["site"] == "lab"
    assert data["spreading_factor"] == 7


def test_rejects_an_unknown_config_key(tmp_path):
    path = write_config(tmp_path, {"site": "lab", "unknown": 1})

    with pytest.raises(ValueError, match="unknown"):
        load_config(path)


def test_rejects_a_config_that_is_not_an_object(tmp_path):
    path = tmp_path / "run.meta.json"
    path.write_text("[]", encoding="utf-8")

    with pytest.raises(ValueError, match="object"):
        load_config(path)


@pytest.mark.parametrize(
    "data",
    [
        {"site": "field"},
        {"placement": "tree"},
        {"spreading_factor": 6},
        {"spreading_factor": 13},
        {"spreading_factor": True},
        {"bandwidth_khz": 0},
        {"coding_rate": ""},
        {"tx_power_dbm": 14.5},
        {"distance_m": -1},
        {"topology": 1},
        {"notes": 1},
        {"run_id": "not-a-run"},
    ],
)
def test_rejects_an_invalid_config_value(tmp_path, data):
    path = write_config(tmp_path, data)

    with pytest.raises(ValueError):
        load_config(path)


def test_loads_a_config_outside_the_current_directory(tmp_path):
    outside = tmp_path.parent / f"{tmp_path.name}-outside.json"
    outside.write_text(json.dumps({"site": "lab"}), encoding="utf-8")

    assert load_config(outside) == {"site": "lab"}


def test_reports_a_missing_config_file(tmp_path):
    with pytest.raises(ValueError, match="cannot read config file"):
        load_config(tmp_path / "missing.json")


def test_reports_an_unreadable_config_file(tmp_path, monkeypatch):
    path = write_config(tmp_path, {"site": "lab"})
    original_read_text = Path.read_text

    def fail_read_text(self, *args, **kwargs):
        if self == path:
            raise PermissionError("permission denied")
        return original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fail_read_text)

    with pytest.raises(ValueError, match="cannot read config file"):
        load_config(path)


def test_reports_a_config_file_that_is_not_utf8(tmp_path):
    path = tmp_path / "run.meta.json"
    path.write_bytes(b"\xff")

    with pytest.raises(ValueError, match="cannot read config file"):
        load_config(path)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_rejects_a_non_finite_distance(value):
    with pytest.raises(ValueError):
        resolve_metadata({}, {"distance_m": value})


def test_cli_values_override_the_config(tmp_path):
    path = write_config(
        tmp_path,
        {
            "site": "lab",
            "placement": "ground",
            "spreading_factor": 7,
            "bandwidth_khz": 125,
            "coding_rate": "4/5",
            "tx_power_dbm": 14,
            "notes": "config",
        },
    )
    config = load_config(path)

    metadata = resolve_metadata(config, {"site": "forest", "notes": "cli", "run_id": None})

    assert metadata == RunMetadata(
        run_id=None,
        site="forest",
        placement="ground",
        spreading_factor=7,
        bandwidth_khz=125,
        coding_rate="4/5",
        tx_power_dbm=14,
        distance_m=None,
        topology=None,
        firmware_version=None,
        notes="cli",
    )


def test_missing_values_become_none():
    metadata = resolve_metadata({}, {})

    assert metadata == RunMetadata(
        run_id=None,
        site=None,
        placement=None,
        spreading_factor=None,
        bandwidth_khz=None,
        coding_rate=None,
        tx_power_dbm=None,
        distance_m=None,
        topology=None,
        firmware_version=None,
        notes=None,
    )


def test_resolves_a_valid_run_id():
    metadata = resolve_metadata({}, {"run_id": "20261205T1430Z_lab_01"})

    assert metadata.run_id == "20261205T1430Z_lab_01"
