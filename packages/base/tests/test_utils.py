from concord.time import utc_datetime
from concord.utils import round_time, tstr


def test_tstr_formats_utc_timestamp():
    value = utc_datetime(2026, 4, 5, 6, 7, 8)

    assert tstr(value) == "20260405T060708Z"


def test_round_time_uses_pandas_frequency_rules():
    value = utc_datetime(2026, 4, 5, 6, 7, 31)

    assert round_time(value, "min") == utc_datetime(2026, 4, 5, 6, 8)
