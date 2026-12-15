import pytest

from adapter.timefmt import calc_ms_time_diff


def test_duration_is_hours_minutes_seconds_milliseconds():
    assert calc_ms_time_diff(0, 88_000) == "00:01:28.000"
    assert calc_ms_time_diff(1_000, 5 * 3600 * 1000 + 1_000) == "05:00:00.000"


def test_a_negative_duration_is_an_error():
    with pytest.raises(ValueError, match="negative duration"):
        calc_ms_time_diff(0, -88_000)
