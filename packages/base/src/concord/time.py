from datetime import datetime, UTC


def utc_datetime(
        year: int, month: int, day: int,
        hour: int = 0, minute: int = 0, second: int = 0,
        microsecond: int = 0
) -> datetime:
    """Create a UTC datetime object."""
    return datetime(year, month, day, hour, minute, second, microsecond, tzinfo=UTC)
