from datetime import UTC, datetime

from gateway_logger.timeutil import format_run_stamp, format_run_time, format_rx_time


def test_formats_a_rx_time_with_milliseconds():
    moment = datetime(2026, 12, 5, 14, 30, 1, 123456, tzinfo=UTC)

    assert format_rx_time(moment) == "2026-12-05T14:30:01.123Z"


def test_formats_run_times_without_milliseconds():
    moment = datetime(2026, 12, 5, 14, 30, 1, 123456, tzinfo=UTC)

    assert format_run_time(moment) == "2026-12-05T14:30:01Z"


def test_formats_the_run_id_stamp():
    moment = datetime(2026, 12, 5, 14, 30, 1, tzinfo=UTC)

    assert format_run_stamp(moment) == "20261205T1430Z"
