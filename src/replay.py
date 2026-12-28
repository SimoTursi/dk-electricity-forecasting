"""Replay the days between the final test and the first live forecast.

These forecasts were NOT saved in advance: they were made later, with the data cut at
10:00 on the day before, as in the final test. The app shows them apart from the live
ones. Do not use them to change the model.
Run with: make replay (again when Energinet has revised the demand of these days)
"""

import pandas as pd

from src.daily import load_actuals, score_days
from src.evaluate import BASELINE, REPORT_DIR, forecast_month
from src.final_test import FINAL_MODEL
from src.forecast import NORMAL_RATIO, level_ratio
from src.validation import (
    ISSUE_HOUR,
    TEST_PERIOD,
    TIMEZONE,
    last_known_hour,
    load_consumption,
)

REPLAY_PERIOD = ("2026-12-09", "2026-12-27")  # the first live forecast is for the 29th
OUTPUT_PATH = REPORT_DIR / "replayed_days.csv"
HOURLY_PATH = REPORT_DIR / "replayed_hourly.csv"


def replay(period: tuple[str, str] = REPLAY_PERIOD) -> pd.DataFrame:
    """Forecast every hour of the period, with the model trained at the month start."""
    # Start from the first day of the month: the model is trained on the first call
    month = (f"{pd.Timestamp(period[0]).replace(day=1):%F}", period[1])
    table = forecast_month(FINAL_MODEL, month)[["forecast"]]
    table["baseline"] = forecast_month(BASELINE, month)["forecast"]
    table = table.round(1).rename_axis("time_utc").reset_index()
    table["day"] = table["time_utc"].dt.tz_convert(TIMEZONE).dt.strftime("%Y-%m-%d")
    return table


def add_data_check(table: pd.DataFrame) -> pd.DataFrame:
    """Add the issue time, and mark the days that start from unusual demand data."""
    consumption = load_consumption()
    issued, unusual = {}, {}
    for day in table["day"].unique():
        date = pd.Timestamp(day)
        ratio = level_ratio(consumption.loc[: last_known_hour(date)])
        unusual[day] = not NORMAL_RATIO[0] <= ratio <= NORMAL_RATIO[1]
        day_before = date - pd.Timedelta(days=1)
        issue = pd.Timestamp(f"{day_before:%F} {ISSUE_HOUR}:00", tz=TIMEZONE)
        issued[day] = issue.isoformat()
    return table.assign(
        created_at=table["day"].map(issued), unusual_data=table["day"].map(unusual)
    )


def check_against_final_test(table: pd.DataFrame) -> int:
    """The days already in the final test must get the same forecasts."""
    test = pd.read_csv(REPORT_DIR / "final_test_hourly.csv", parse_dates=["time_utc"])
    both = table.merge(test, on="time_utc", suffixes=("", "_test"))
    gap = (both["forecast"] - both["forecast_test"]).abs().max()
    if both.empty or gap > 0.1:
        raise ValueError(f"The replay differs from the final test by up to {gap} MWh")
    return both["day"].nunique()


def main() -> None:
    table = replay()
    same = check_against_final_test(table)
    print(f"{same} days up to {TEST_PERIOD[1]} are the same as in the final test")

    table = add_data_check(table[table["day"] >= REPLAY_PERIOD[0]])
    actuals = load_actuals(table["time_utc"])
    scores = score_days(table, actuals)
    hourly = table.merge(actuals, on="time_utc").round(1)
    columns = ["time_utc", "actual", "forecast", "baseline"]
    hourly[columns].to_csv(HOURLY_PATH, index=False)
    # Only a live forecast can be early or late for the market
    scores = scores.drop(columns="before_bids_close")
    scores.to_csv(OUTPUT_PATH, index=False)
    print(scores.to_string(index=False))
    print(scores[["mean_load", "model_error", "baseline_error"]].mean().round(1))


if __name__ == "__main__":
    main()
