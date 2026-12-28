"""Forecast tomorrow with the final model and save the result for the app.

The steps are the same as in the final test: the model is trained with the data known
at the start of the month, then reads the values known at 10:00 today.
Run with: make forecast
"""

import json
import sys
from pathlib import Path

import pandas as pd

from src.baseline import seasonal_naive
from src.lightgbm_model import LightGBMForecaster
from src.validation import TIMEZONE, hours_of_day, last_known_hour, load_consumption
from src.weather import load_weather

OUTPUT_PATH = Path("data/processed/next_day.json")

WEEK = pd.Timedelta(days=7)
YEAR = pd.Timedelta(days=364)  # 52 weeks, so that weekdays match
# Last week divided by the same week one year before. From January 2025 to 19 December
# 2026 it stayed between 0.91 and 1.28: outside these limits the data looks wrong.
NORMAL_RATIO = (0.90, 1.30)


class ForecastError(RuntimeError):
    """The data is not good enough to make a forecast."""


def level_ratio(history: pd.Series) -> float:
    """Compare the last known week with the same week one year before."""
    end = history.index[-1]
    this_year = history.loc[history.index > end - WEEK].mean()
    year_before = history.loc[
        (history.index > end - YEAR - WEEK) & (history.index <= end - YEAR)
    ].mean()
    return this_year / year_before


def forecast_day(
    day: pd.Timestamp, consumption: pd.Series, weather: pd.DataFrame
) -> pd.DataFrame:
    """Forecast one day with the data known at 10:00 on the day before."""
    hours, cut = hours_of_day(day), last_known_hour(day)
    history = consumption.loc[:cut]
    if history.empty or history.index[-1] != cut or pd.isna(history.iloc[-1]):
        raise ForecastError(
            f"Consumption is needed up to {cut:%Y-%m-%d %H:%M} UTC, but it is not "
            "published yet. Try again after 10:00 Danish time."
        )
    if weather.reindex(hours).isna().any(axis=None):
        raise ForecastError(f"Some weather forecasts for {day:%Y-%m-%d} are missing.")

    model = LightGBMForecaster(weather)
    month_start = day.replace(day=1)
    # The first call of a month trains the model. The second one only reads new values
    model(consumption.loc[: last_known_hour(month_start)], hours_of_day(month_start))
    table = pd.DataFrame(
        {"forecast": model(history, hours), "baseline": seasonal_naive(history, hours)}
    )
    if table["forecast"].isna().any():
        raise ForecastError("The model gave no forecast for some hours.")
    return table


def tomorrow(now: pd.Timestamp) -> pd.Timestamp:
    """Return the day after `now`, in Danish time."""
    return pd.Timestamp((now.tz_convert(TIMEZONE) + pd.DateOffset(days=1)).date())


def make_forecast(now: pd.Timestamp) -> tuple[pd.DataFrame, dict]:
    """Forecast tomorrow. Return the hourly values, and when and from what they were made."""
    day = tomorrow(now)
    consumption = load_consumption()
    table = forecast_day(day, consumption, load_weather()).round(1)
    cut = last_known_hour(day)
    ratio = level_ratio(consumption.loc[:cut])
    details = {
        "day": f"{day:%Y-%m-%d}",
        "created_at": now.isoformat(timespec="minutes"),
        "data_until": cut.isoformat(),
        "level_ratio": round(ratio, 3),
        "unusual_data": not NORMAL_RATIO[0] <= ratio <= NORMAL_RATIO[1],
    }
    return table, details


def print_summary(table: pd.DataFrame, details: dict) -> None:
    """Print the daily total, and a warning if the input data looks wrong."""
    print(f"{details['day']}: {table['forecast'].sum() / 1000:.1f} GWh")
    if details["unusual_data"]:
        print(
            f"Warning: last week is {details['level_ratio']:.0%} of the same week one year "
            "before. The provisional data may be wrong, and so may this forecast."
        )


def main() -> None:
    try:
        table, details = make_forecast(pd.Timestamp.now(tz=TIMEZONE))
    except ForecastError as error:
        sys.exit(f"No forecast. {error}")

    hours = table.rename_axis("time_utc").reset_index()
    hours["time_utc"] = [time.isoformat() for time in table.index]
    result = {**details, "hours": hours.to_dict("records")}
    OUTPUT_PATH.write_text(json.dumps(result, indent=1))
    print_summary(table, details)


if __name__ == "__main__":
    main()
