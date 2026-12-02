from datetime import date

from concord.time import DayList

# TODO: This should be in the storage packages.

def available_days(start: date, end: date, **kwargs) -> DayList:
    """Return a list of available days for a product in a time range."""
    ...
