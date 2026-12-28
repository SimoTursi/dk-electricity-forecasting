"""Numbers and sentences shown in the app. No Streamlit here, so they are easy to test."""

import json
from datetime import date
from pathlib import Path

import pandas as pd

TIMEZONE = "Europe/Copenhagen"
DATA_PATH = Path(__file__).parents[1] / "reports" / "final_test_hourly.csv"
LIVE_DIR = Path(__file__).parents[1] / "data" / "live"
NEXT_DAY_PATH = Path(__file__).parents[1] / "data" / "processed" / "next_day.json"


def add_clock(hours: pd.DataFrame) -> pd.DataFrame:
    """Add the Danish date and clock time of each hour."""
    clock = hours["time_utc"].dt.tz_convert(TIMEZONE)
    hours["date"] = clock.dt.date
    hours["clock"] = clock.dt.strftime("%H:%M")
    # In October one hour happens twice: give the second one its own label
    repeated = hours.duplicated(["date", "clock"])
    hours.loc[repeated, "clock"] += " again"
    return hours


def load_hours(path: Path = DATA_PATH) -> pd.DataFrame:
    """Load actual consumption, forecast and baseline, one row per hour."""
    hours = add_clock(pd.read_csv(path, parse_dates=["time_utc"]))
    hours["model_error"] = (hours["forecast"] - hours["actual"]).abs()
    hours["baseline_error"] = (hours["baseline"] - hours["actual"]).abs()
    return hours


def load_live(folder: Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """Load the forecasts saved every day by GitHub Actions, and their scores."""
    folder = folder or LIVE_DIR
    if not (folder / "forecasts.csv").exists():
        return None
    forecasts = pd.read_csv(folder / "forecasts.csv", parse_dates=["time_utc"])
    return forecasts, pd.read_csv(folder / "scores.csv", parse_dates=["day"])


def load_next_day(
    forecasts: pd.DataFrame | None, path: Path | None = None
) -> tuple[pd.DataFrame, dict] | None:
    """Return the newest forecast: from the daily log, or from `make forecast`."""
    found = []
    path = path or NEXT_DAY_PATH
    if path.exists():
        details = json.loads(path.read_text())
        hours = pd.DataFrame(details.pop("hours"))
        hours["time_utc"] = pd.to_datetime(hours["time_utc"], utc=True)
        found.append((hours, details))
    if forecasts is not None:
        hours = forecasts[forecasts["day"] == forecasts["day"].max()]
        columns = ["day", "created_at", "level_ratio", "unusual_data"]
        details = hours[columns].iloc[0].to_dict()
        found.append((hours[["time_utc", "forecast", "baseline"]], details))
    if not found:
        return None
    # For the same day, the last one wins: the saved log cannot be changed afterwards
    hours, details = max(reversed(found), key=lambda item: item[1]["day"])
    return add_clock(hours.reset_index(drop=True)), details


def describe_live(forecasts: pd.DataFrame, scores: pd.DataFrame) -> dict[str, str]:
    """Describe how the daily forecasts are doing, without mixing in provisional days."""
    saved = forecasts["day"].nunique()
    start = pd.Timestamp(forecasts["day"].min())
    since = f"{start.day} {start:%B %Y}"
    revised = scores[scores["status"] == "revised"]
    waiting = len(scores) - len(revised)
    if len(revised):
        error, baseline = revised[["model_error", "baseline_error"]].mean()
        share = error / revised["mean_load"].mean()
        headline = (
            f"Off by {error:.1f} MWh an hour, {share:.1%} of demand, "
            f"over {count(len(revised), 'day')}."
        )
        detail = f"Copying the week before was off by {baseline:.1f}."
    else:
        headline = f"{count(saved, 'forecast')} saved, no final result yet."
        detail = "Demand figures take about three weeks to be revised."
    if waiting:
        detail += f" {count(waiting, 'day')} compared with provisional demand so far."
    late = int((~scores["before_bids_close"].astype(bool)).sum())
    if late:
        detail += f" {count(late, 'forecast')} came after bids closed at 12:00."
    return {"since": since, "headline": headline, "detail": detail}


def count(number: int, name: str) -> str:
    """Write a number with its noun: 1 day, 2 days."""
    return f"{number} {name}" + ("" if number == 1 else "s")


def describe_next_day(
    hours: pd.DataFrame, details: dict, today: date
) -> dict[str, str]:
    """Describe the forecast of a day that has no actual values yet."""
    day = hours["date"].iloc[0]
    name = f"{day:%A} {day.day} {day:%B}"
    is_tomorrow = (day - today).days == 1
    peak = hours.loc[hours["forecast"].idxmax()]
    created = pd.Timestamp(details["created_at"])
    return {
        "title": f"Tomorrow, {name}" if is_tomorrow else f"Latest forecast: {name}",
        "total": f"About {hours['forecast'].sum() / 1000:.1f} GWh over the day.",
        "peak": (
            f"The busiest hour should be {peak['clock']}, "
            f"with about {peak['forecast']:,.0f} MWh."
        ),
        "created": f"Made on {created.day} {created:%B} at {created:%H:%M}, Danish time.",
        "warning": (
            "Demand in the last week was reported at "
            f"{details['level_ratio']:.0%} of the same week a year before. The provisional "
            "data may be wrong, so the real demand could be well outside the shaded range."
        ),
    }


def summarise_days(hours: pd.DataFrame) -> pd.DataFrame:
    """Return the average error of each day, for the model and the baseline."""
    days = hours.groupby("date")[["actual", "model_error", "baseline_error"]].mean()
    return days.rename(columns={"actual": "mean_load"})


def describe_day(day: pd.DataFrame) -> dict[str, str]:
    """Describe one day in plain sentences."""
    error, baseline = day["model_error"].mean(), day["baseline_error"].mean()
    share = error / day["actual"].mean()
    used, expected = day["actual"].sum() / 1000, day["forecast"].sum() / 1000
    peak = day.loc[day["actual"].idxmax()]
    gap = peak["forecast"] - peak["actual"]
    when = day["date"].iloc[0]
    direction = "too low" if gap < 0 else "too high"
    verdict = "closer than" if error < baseline else "no better than"
    return {
        "headline": (
            f"On {when.day} {when:%B} the forecast was off by {error:.0f} MWh "
            f"an hour, or {share:.1%}."
        ),
        "total": (
            f"Eastern Denmark used {used:.1f} GWh that day and the forecast said "
            f"{expected:.1f}. It was {verdict} copying the same day of the week before, "
            f"which was off by {baseline:.0f} MWh an hour."
        ),
        "peak": (
            f"Demand peaked at {peak['clock']} with {peak['actual']:,.0f} MWh. "
            f"For that hour the forecast was {abs(gap):.0f} MWh {direction}."
        ),
    }
