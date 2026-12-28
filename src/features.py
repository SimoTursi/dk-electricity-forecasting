"""Features for the machine learning model.

Training and forecasting use the same function, and every row uses only data
that was known when the forecast for its day was issued.
"""

import holidays
import numpy as np
import pandas as pd

from src.validation import TIMEZONE, last_known_hour

# All these hours are known at 10:00 on the day before, for any target hour
LAGS = (48, 72, 168, 336)
DAY, WEEK = 24, 7 * 24
# Longest look-back needed to build one row, with a margin
HISTORY_NEEDED = pd.Timedelta(days=21)


def add_weather(
    features: pd.DataFrame, weather: pd.DataFrame, cuts: pd.DatetimeIndex
) -> None:
    """Add three inputs per variable: hour, whole day, and change from the last week.

    `weather` holds values forecast 48 hours ahead (see src/weather.py).
    """
    weather_dates = weather.index.tz_convert(TIMEZONE).date
    dates = features.index.tz_convert(TIMEZONE).date
    for name, values in weather.items():
        features[name] = values.reindex(features.index).to_numpy()
        # Averages come from the full series, not only from the rows requested
        day_mean = values.groupby(weather_dates).mean()
        features[f"{name}_day"] = day_mean.reindex(dates).to_numpy()
        # The model predicts the distance from last week's consumption, so what
        # matters is how different the day is from that week
        week_mean = values.rolling(WEEK, min_periods=WEEK // 2).mean()
        features[f"{name}_change"] = (
            features[f"{name}_day"] - week_mean.reindex(cuts).to_numpy()
        )


def build_features(
    history: pd.Series,
    hours: pd.DatetimeIndex,
    weather: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Return one row of features for each UTC hour to predict."""
    clock = hours.tz_convert(TIMEZONE)
    dates = clock.tz_localize(None).normalize()
    features = pd.DataFrame(index=hours)

    # Calendar: people follow the Danish clock and Danish holidays
    features["hour"] = clock.hour
    features["weekday"] = clock.dayofweek
    features["day_of_year"] = clock.dayofyear
    years = range(dates.min().year - 1, dates.max().year + 2)
    holiday_dates = pd.DatetimeIndex(list(holidays.Denmark(years=years)))
    one_day = pd.Timedelta(days=1)
    features["is_holiday"] = dates.isin(holiday_dates).astype(int)
    features["after_holiday"] = (dates - one_day).isin(holiday_dates).astype(int)
    features["before_holiday"] = (dates + one_day).isin(holiday_dates).astype(int)
    # The value one week ago is misleading if that day was a holiday
    features["holiday_last_week"] = (
        (dates - 7 * one_day).isin(holiday_dates).astype(int)
    )
    # Not official holidays, but most workplaces close
    christmas_or_new_year = (dates.month == 12) & np.isin(dates.day, [24, 31])
    features["is_eve"] = christmas_or_new_year.astype(int)

    # Past consumption at fixed distances
    for lag in LAGS:
        past = hours - pd.Timedelta(hours=lag)
        features[f"lag_{lag}"] = history.reindex(past).to_numpy()

    # Recent level, measured at the last hour known when the forecast is issued
    cuts = pd.DatetimeIndex(dates.map({d: last_known_hour(d) for d in dates.unique()}))
    level_day = history.rolling(DAY, min_periods=DAY // 2).mean()
    level_week = history.rolling(WEEK, min_periods=WEEK // 2).mean()
    features["level_day"] = level_day.reindex(cuts).to_numpy()
    features["level_week"] = level_week.reindex(cuts).to_numpy()
    # How the last known day compares with the same hours one week before
    week_before = level_day.reindex(cuts - pd.Timedelta(hours=WEEK)).to_numpy()
    features["level_change"] = features["level_day"] - week_before
    if weather is not None:
        add_weather(features, weather, cuts)
    return features
