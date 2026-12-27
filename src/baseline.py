"""Seasonal naive baseline: same hour, same weekday, previous week."""

import numpy as np
import pandas as pd

from src.validation import TIMEZONE


def seasonal_naive(history: pd.Series, hours: pd.DatetimeIndex) -> pd.Series:
    """Copy the value seen at the same Danish clock time seven days earlier.

    Clock time matters because people follow the clock, not UTC: when the clock
    changes, "168 hours earlier" would be a different hour of the day.
    """
    clock_time = hours.tz_convert(TIMEZONE).tz_localize(None)
    week_before = (clock_time - pd.Timedelta(days=7)).tz_localize(
        TIMEZONE,
        nonexistent="shift_forward",  # 02:00 skipped in spring: use 03:00
        ambiguous=np.ones(len(hours), dtype=bool),  # 02:00 twice in autumn: use first
    )
    values = history.reindex(week_before.tz_convert("UTC")).to_numpy()
    return pd.Series(values, index=hours)
