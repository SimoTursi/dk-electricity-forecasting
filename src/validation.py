"""Walk-forward validation: replay the past, one forecast per day.

For every target day D, the model receives only the data that was available at
10:00 Danish time on day D-1, and predicts all the hours of day D.
"""

from collections.abc import Callable
from pathlib import Path

import duckdb
import pandas as pd

DB_PATH = Path("data/processed/consumption.duckdb")
TIMEZONE = "Europe/Copenhagen"

ISSUE_HOUR = 10
# An hour is usable 3 hours after it starts (1 hour to end, 2 to be published).
# Assumption, based on one check of the live API: see docs/VALIDATION.md
PUBLICATION_DELAY = pd.Timedelta(hours=3)

# First and last target day, both included
VALIDATION_PERIOD = ("2025-09-01", "2026-08-31")
TEST_PERIOD = ("2026-09-01", "2026-12-08")  # used only once, at the end

# A model takes the known history and the hours to predict, and returns a forecast
Model = Callable[[pd.Series, pd.DatetimeIndex], pd.Series]


def load_consumption(db_path: Path = DB_PATH) -> pd.Series:
    """Load hourly consumption in MWh, indexed by UTC time."""
    with duckdb.connect(str(db_path), read_only=True) as connection:
        frame = connection.execute(
            "SELECT time_utc, consumption_mwh FROM consumption ORDER BY time_utc"
        ).df()
    index = pd.DatetimeIndex(frame["time_utc"], name="time_utc").tz_localize("UTC")
    return pd.Series(frame["consumption_mwh"].to_numpy(), index=index, name="mwh")


def hours_of_day(day: pd.Timestamp) -> pd.DatetimeIndex:
    """Return the UTC hours of a Danish day: 24, or 23/25 when the clock changes."""
    start = pd.Timestamp(day.date(), tz=TIMEZONE)
    end = pd.Timestamp((day + pd.Timedelta(days=1)).date(), tz=TIMEZONE)
    return pd.date_range(
        start.tz_convert("UTC"), end.tz_convert("UTC"), freq="h", inclusive="left"
    )


def last_known_hour(day: pd.Timestamp) -> pd.Timestamp:
    """Return the newest UTC hour available when the forecast for `day` is issued."""
    previous_day = (day - pd.Timedelta(days=1)).date()
    issue_time = pd.Timestamp(f"{previous_day} {ISSUE_HOUR}:00", tz=TIMEZONE)
    return issue_time.tz_convert("UTC") - PUBLICATION_DELAY


def walk_forward(
    model: Model, consumption: pd.Series, period: tuple[str, str]
) -> pd.DataFrame:
    """Forecast every day of the period and return actual and forecast values."""
    results = []
    for day in pd.date_range(*period, freq="D"):
        hours = hours_of_day(day)
        # The model never receives anything newer than this cut
        history = consumption.loc[: last_known_hour(day)]
        forecast = model(history, hours).reindex(hours)
        if forecast.isna().any():
            raise ValueError(f"The model gave no forecast for some hours of {day:%F}")
        results.append(
            pd.DataFrame({"actual": consumption.reindex(hours), "forecast": forecast})
        )
    return pd.concat(results).rename_axis("time_utc")


def score(results: pd.DataFrame) -> pd.Series:
    """Summarise the errors. Hours without an actual value are excluded."""
    known = results.dropna(subset=["actual"])
    error = known["forecast"] - known["actual"]
    mae = error.abs().mean()
    return pd.Series(
        {
            "hours": len(known),
            "mae_mwh": mae,
            "mape_pct": (error.abs() / known["actual"]).mean() * 100,
            "mae_pct_of_mean_load": mae / known["actual"].mean() * 100,
            "bias_mwh": error.mean(),  # negative: the forecast is too low
        }
    )
