"""Numbers and sentences shown in the app. No Streamlit here, so they are easy to test."""

import json
from datetime import date
from pathlib import Path

import pandas as pd

TIMEZONE = "Europe/Copenhagen"
DATA_PATH = Path(__file__).parents[1] / "reports" / "final_test_hourly.csv"
REPLAY_PATH = Path(__file__).parents[1] / "reports" / "replayed_days.csv"
REPLAY_HOURS_PATH = REPLAY_PATH.with_name("replayed_hourly.csv")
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
    return add_errors(pd.read_csv(path, parse_dates=["time_utc"]))


def add_errors(hours: pd.DataFrame) -> pd.DataFrame:
    """Add the Danish time and the size of both errors."""
    hours = add_clock(hours)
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
        details = hours[["day", "created_at"]].iloc[0].to_dict()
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
        load = revised["mean_load"].mean()
        headline = (
            f"Off by {error:.1f} MWh an hour, {error / load:.1%} of demand, "
            f"over {count(len(revised), 'day')}."
        )
        detail = f"The baseline was off by {baseline:.1f} MWh, {baseline / load:.1%}."
    else:
        headline = f"{count(saved, 'forecast')} saved, no final result yet."
        detail = "Demand figures take about three weeks to be revised."
    if waiting:
        detail += f" {count(waiting, 'day')} compared with provisional demand so far."
    late = int((~scores["before_bids_close"].astype(bool)).sum())
    if late:
        detail += f" {count(late, 'forecast')} came after bids closed at 12:00."
    return {"since": since, "headline": headline, "detail": detail}


def load_replayed(path: Path = REPLAY_PATH) -> pd.DataFrame:
    """Load the days before the first live forecast. They were forecast afterwards."""
    return pd.read_csv(path, parse_dates=["day"])


def load_compared_hours(
    forecasts: pd.DataFrame, scores: pd.DataFrame, folder: Path | None = None
) -> pd.DataFrame:
    """Load the hours of the replayed days, and of the live days that have a score."""
    replayed = pd.read_csv(REPLAY_HOURS_PATH, parse_dates=["time_utc"])
    parts = [replayed.assign(live=False)]
    if len(scores):
        path = (folder or LIVE_DIR) / "actuals.csv"
        actuals = pd.read_csv(path, parse_dates=["time_utc"])
        scored = forecasts["day"].isin(scores["day"].dt.strftime("%Y-%m-%d"))
        hours = forecasts[scored].merge(actuals, on="time_utc")
        columns = ["time_utc", "actual", "forecast", "baseline"]
        parts.append(hours[columns].assign(live=True))
    return add_errors(pd.concat(parts, ignore_index=True))


def describe_results(
    scores: pd.DataFrame, replayed: pd.DataFrame, status: str
) -> dict[str, str]:
    """Average error of the days with this kind of demand data, live and replayed."""
    live = scores[scores["status"] == status]
    again = replayed[replayed["status"] == status]
    number = len(live) + len(again)
    if number == 0:
        return {"value": "–", "note": "No days yet."}
    # Sums and not a table of all days: joining an empty table changes its types
    columns = ["model_error", "baseline_error", "mean_load"]
    error, baseline, load = (live[columns].sum() + again[columns].sum()) / number
    return {
        "value": f"{error:.0f} MWh",
        "note": (
            f"**{error / load:.1%} of demand.** Average error over "
            f"{count(number, 'day')}: {len(again)} replayed, {len(live)} live. "
            f"Baseline: {baseline:.0f} MWh, {baseline / load:.1%}."
        ),
    }


def describe_replayed(replayed: pd.DataFrame) -> str:
    """Describe the replayed days, always apart from the live ones."""
    first, last = replayed["day"].min(), replayed["day"].max()
    text = (
        f"The grey bars are not live: {first.day} {first:%B} to {last.day} {last:%B} was "
        "forecast later, using only what was known at 10:00 the day before."
    )
    if (replayed["status"] == "provisional").any():
        text += (
            " Demand reported from 21 December is unusually low. It is provisional and may "
            "be corrected, so these errors may change."
        )
    return text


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
            f"{expected:.1f}. It was {verdict} the baseline, "
            f"which was off by {baseline:.0f} MWh an hour, or "
            f"{baseline / day['actual'].mean():.1%}."
        ),
        "peak": (
            f"Demand peaked at {peak['clock']} with {peak['actual']:,.0f} MWh. "
            f"For that hour the forecast was {abs(gap):.0f} MWh {direction}."
        ),
    }
