from datetime import UTC, datetime

import pytest
from gateway_logger.run_id import generate_run_id, validate_run_id

START = datetime(2026, 12, 5, 14, 30, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    "run_id",
    [
        "20261205T1430Z_lab_01",
        "20261205T1430Z_campus_99",
        "20261205T1430Z_forest_42",
    ],
)
def test_accepts_a_valid_run_id(run_id):
    validate_run_id(run_id)


@pytest.mark.parametrize(
    "run_id",
    [
        "20261205T1430Z_lab_1",
        "20261205T143Z_lab_01",
        "2026-12-05T14:30Z_lab_01",
        "20261205T1430Z_field_01",
        "20261205T1430Z_lab_100",
        "20261205T1430Z_lab_01_extra",
        "\u0662\u0660\u0662\u0666\u0661\u0662\u0660\u0665T1430Z_lab_01",
    ],
)
def test_rejects_an_invalid_run_id(run_id):
    with pytest.raises(ValueError):
        validate_run_id(run_id)


def test_generates_the_first_run_id(tmp_path):
    assert generate_run_id(START, "lab", tmp_path) == "20261205T1430Z_lab_01"


def test_generates_the_next_run_id(tmp_path):
    (tmp_path / "20261205T1430Z_lab_01").mkdir()
    (tmp_path / "20261205T1430Z_lab_03").mkdir()
    (tmp_path / "20261205T1430Z_lab_not-a-number").mkdir()
    (tmp_path / "20261205T1431Z_lab_09").mkdir()

    assert generate_run_id(START, "lab", tmp_path) == "20261205T1430Z_lab_04"


def test_ignores_runs_of_another_site(tmp_path):
    (tmp_path / "20261205T1430Z_campus_05").mkdir()

    assert generate_run_id(START, "lab", tmp_path) == "20261205T1430Z_lab_01"


def test_ignores_a_folder_with_non_ascii_digits(tmp_path):
    (tmp_path / "20261205T1430Z_lab_\u0660\u0661").mkdir()

    assert generate_run_id(START, "lab", tmp_path) == "20261205T1430Z_lab_01"


def test_rejects_an_unknown_site(tmp_path):
    with pytest.raises(ValueError):
        generate_run_id(START, "field", tmp_path)


def test_refuses_a_number_above_ninety_nine(tmp_path):
    (tmp_path / "20261205T1430Z_lab_99").mkdir()

    with pytest.raises(ValueError):
        generate_run_id(START, "lab", tmp_path)
