"""Daily job: forecast tomorrow, add it to the log, and score the earlier forecasts.

GitHub Actions runs it every day (.github/workflows/daily-forecast.yml) and saves the log
in the branch `forecast-log`. A saved forecast is never changed or replaced.
Run by hand with: make daily
"""

import sys
from pathlib import Path

import duckdb
import pandas as pd

from src.forecast import ForecastError, make_forecast, print_summary, tomorrow
from src.validation import DB_PATH, ISSUE_HOUR, TIMEZONE, hours_of_day

LOG_DIR = Path("log")
BIDS_CLOSE_HOUR = 12  # the day-ahead market closes at 12:00 on the day before

LOG_README = """# Forecast log

Written every day by the workflow "Daily forecast". Do not edit by hand.

- `forecasts.csv`: one row per hour. Rows are only added, never changed.
- `actuals.csv`: actual demand for the same hours. `Initial` values are provisional.
- `scores.csv`: average error of each day. Only days marked `revised` are reliable.

Demand: Energinet (www.energidataservice.dk), CC BY 4.0.
[Weather data by Open-Meteo.com](https://open-meteo.com/), CC BY 4.0.
"""


def read_log(log_dir: Path) -> pd.DataFrame:
    """Read the saved forecasts. The table is empty before the first one."""
    path = log_dir / "forecasts.csv"
    if not path.exists():
        return pd.DataFrame(columns=["day"])
    return pd.read_csv(path, parse_dates=["time_utc"])


def add_forecast(table: pd.DataFrame, details: dict, log_dir: Path) -> None:
    """Append one day to the log. Refuse to replace a day that is already there."""
    if details["day"] in set(read_log(log_dir)["day"]):
        raise ValueError(f"{details['day']} is already in the log")
    rows = table.rename_axis("time_utc").reset_index()
    rows.insert(0, "day", details["day"])
    rows = rows.assign(**{key: details[key] for key in details if key != "day"})
    path = log_dir / "forecasts.csv"
    rows.to_csv(path, mode="a", header=not path.exists(), index=False)


def load_actuals(hours: pd.Series, db_path: Path = DB_PATH) -> pd.DataFrame:
    """Return the actual demand published so far for the given UTC hours."""
    with duckdb.connect(str(db_path), read_only=True) as connection:
        actuals = connection.execute(
            """
            SELECT time_utc, consumption_mwh AS actual, version
            FROM consumption
            WHERE consumption_mwh IS NOT NULL AND time_utc >= ?
            ORDER BY time_utc
            """,
            [hours.min().tz_localize(None).to_pydatetime()],
        ).df()
    actuals["time_utc"] = actuals["time_utc"].dt.tz_localize("UTC")
    return actuals[actuals["time_utc"].isin(hours)]


def score_days(log: pd.DataFrame, actuals: pd.DataFrame) -> pd.DataFrame:
    """Score every day whose actual demand is complete."""
    rows = []
    for day, hours in log.merge(actuals, on="time_utc").groupby("day"):
        if len(hours) < len(hours_of_day(pd.Timestamp(day))):
            continue
        created = pd.Timestamp(hours["created_at"].iloc[0]).tz_convert(TIMEZONE)
        day_before = pd.Timestamp(day) - pd.Timedelta(days=1)
        deadline = pd.Timestamp(f"{day_before:%F} {BIDS_CLOSE_HOUR}:00", tz=TIMEZONE)
        provisional = (hours["version"] == "Initial").any()
        rows.append(
            {
                "day": day,
                "mean_load": hours["actual"].mean(),
                "model_error": (hours["forecast"] - hours["actual"]).abs().mean(),
                "baseline_error": (hours["baseline"] - hours["actual"]).abs().mean(),
                "status": "provisional" if provisional else "revised",
                "unusual_data": hours["unusual_data"].iloc[0],
                "before_bids_close": created <= deadline,
            }
        )
    columns = ["day", "mean_load", "model_error", "baseline_error", "status"]
    columns += ["unusual_data", "before_bids_close"]
    return pd.DataFrame(rows, columns=columns).round(1)


def run(now: pd.Timestamp, log_dir: Path = LOG_DIR) -> None:
    """Add tomorrow's forecast if it is missing, then update the scores."""
    if now.tz_convert(TIMEZONE).hour < ISSUE_HOUR:
        print(f"Too early: forecasts are made after {ISSUE_HOUR}:00 Danish time.")
        return
    log_dir.mkdir(parents=True, exist_ok=True)
    day = f"{tomorrow(now):%Y-%m-%d}"
    if day in set(read_log(log_dir)["day"]):
        print(f"{day}: already in the log, not changed")
    else:
        table, details = make_forecast(now)
        add_forecast(table, details, log_dir)
        print_summary(table, details)

    log = read_log(log_dir)
    actuals = load_actuals(log["time_utc"])
    scores = score_days(log, actuals)
    actuals.to_csv(log_dir / "actuals.csv", index=False)
    scores.to_csv(log_dir / "scores.csv", index=False)
    (log_dir / "README.md").write_text(LOG_README)
    print(f"{log['day'].nunique()} forecasts in the log, {len(scores)} days scored")


def main() -> None:
    try:
        run(pd.Timestamp.now(tz=TIMEZONE))
    except ForecastError as error:
        sys.exit(f"No forecast. {error}")


if __name__ == "__main__":
    main()
