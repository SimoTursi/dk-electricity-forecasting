"""Tests for the app: numbers, sentences, and that the page opens without errors."""

import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

APP_DIR = Path(__file__).parents[1] / "app"
sys.path.insert(0, str(APP_DIR))

import summary
from summary import (
    describe_day,
    describe_live,
    describe_next_day,
    load_hours,
    load_live,
    load_next_day,
    summarise_days,
)


@pytest.fixture(scope="module")
def hours():
    return load_hours()


def test_app_shows_the_same_error_as_the_report(hours):
    report = pd.read_csv("reports/final_test.csv", index_col="model")["mae_mwh"]
    assert hours["model_error"].mean() == pytest.approx(
        report["lightgbm_weather"], abs=0.05
    )
    assert hours["baseline_error"].mean() == pytest.approx(
        report["seasonal_naive"], abs=0.05
    )


def test_every_day_is_complete_and_the_repeated_hour_has_its_own_label(hours):
    sizes = hours.groupby("date").size()
    assert len(sizes) == 99
    assert sizes[date(2026, 10, 25)] == 25
    assert sizes.drop(date(2026, 10, 25)).eq(24).all()
    assert not hours.duplicated(["date", "clock"]).any()


def test_sentences_match_the_numbers():
    day = pd.DataFrame(
        {
            "date": [date(2026, 9, 1)] * 2,
            "clock": ["00:00", "01:00"],
            "actual": [1000.0, 2000.0],
            "forecast": [1100.0, 1800.0],
            "model_error": [100.0, 200.0],
            "baseline_error": [50.0, 50.0],
        }
    )
    text = describe_day(day)
    assert text["headline"].startswith("On 1 September")
    assert "150 MWh an hour, or 10.0%" in text["headline"]
    assert "used 3.0 GWh" in text["total"]
    assert "no better than" in text["total"]
    assert "peaked at 01:00" in text["peak"]
    assert "200 MWh too low" in text["peak"]


def test_page_opens_and_changes_day(hours):
    app = AppTest.from_file(str(APP_DIR / "streamlit_app.py"), default_timeout=30).run()
    assert not app.exception
    app.date_input[0].set_value(date(2026, 10, 25)).run()
    assert not app.exception
    chosen = hours[hours["date"] == date(2026, 10, 25)]
    assert describe_day(chosen)["headline"] in [item.value for item in app.subheader]
    assert len(summarise_days(hours)) == 99


def test_next_day_forecast_is_described_and_can_be_missing(tmp_path):
    path = tmp_path / "next_day.json"
    assert load_next_day(None, path) is None
    times = pd.date_range("2026-12-28 23:00", periods=24, freq="h", tz="UTC")
    rows = [
        {"time_utc": time.isoformat(), "forecast": 1500.0 + i, "baseline": 1400.0}
        for i, time in enumerate(times)
    ]
    saved = {
        "day": "2026-12-29",
        "created_at": "2026-12-28T11:40+01:00",
        "level_ratio": 0.84,
        "unusual_data": True,
        "hours": rows,
    }
    path.write_text(json.dumps(saved))
    hours, details = load_next_day(None, path)
    text = describe_next_day(hours, details, today=date(2026, 12, 28))
    assert text["title"] == "Tomorrow, Tuesday 29 December"
    assert "36.3 GWh" in text["total"]
    assert "23:00" in text["peak"]
    assert "84%" in text["warning"]
    # The day after, the same file must not be called "tomorrow"
    old = describe_next_day(hours, details, today=date(2026, 12, 29))
    assert old["title"].startswith("Latest forecast")


def write_live_log(folder, statuses):
    """Write an invented log: one more forecast than the days with a score."""
    days = pd.date_range("2027-01-01", periods=len(statuses) + 1)
    rows = [
        {
            "day": f"{day:%Y-%m-%d}",
            "time_utc": time.tz_convert("UTC").isoformat(),
            "forecast": 1700.0,
            "baseline": 1600.0,
            "created_at": "2026-12-31T10:10+01:00",
            "level_ratio": 1.0,
            "unusual_data": False,
        }
        for day in days
        for time in pd.date_range(day, periods=24, freq="h", tz="Europe/Copenhagen")
    ]
    pd.DataFrame(rows).to_csv(folder / "forecasts.csv", index=False)
    scores = pd.DataFrame(
        {
            "day": [f"{day:%Y-%m-%d}" for day in days[:-1]],
            "mean_load": 2000.0,
            "model_error": [100.0 if s == "revised" else 900.0 for s in statuses],
            "baseline_error": 150.0,
            "status": statuses,
            "before_bids_close": [i > 0 for i in range(len(statuses))],
        }
    )
    scores.to_csv(folder / "scores.csv", index=False)


def test_live_accuracy_uses_only_revised_days(tmp_path):
    write_live_log(tmp_path, ["revised", "revised", "provisional"])
    text = describe_live(*load_live(tmp_path))
    assert "100.0 MWh an hour, 5.0% of demand, over 2 days" in text["headline"]
    assert "1 day compared with provisional demand" in text["detail"]
    assert "1 forecast came after bids closed" in text["detail"]


def test_live_section_before_the_first_result(tmp_path):
    assert load_live(tmp_path) is None
    write_live_log(tmp_path, [])
    text = describe_live(*load_live(tmp_path))
    assert text["headline"] == "1 forecast saved, no final result yet."


def test_newest_forecast_is_shown_and_the_log_wins_for_the_same_day(tmp_path):
    write_live_log(tmp_path, ["revised"])  # last forecast: 2 January
    log, _ = load_live(tmp_path)
    path = tmp_path / "next_day.json"
    times = pd.date_range("2027-01-01 23:00", periods=24, freq="h", tz="UTC")
    rows = [
        {"time_utc": t.isoformat(), "forecast": 1.0, "baseline": 1.0} for t in times
    ]
    for day, expected in (("2027-01-02", 1700.0), ("2027-01-03", 1.0)):
        path.write_text(json.dumps({"day": day, "hours": rows}))
        hours, details = load_next_day(log, path)
        assert details["day"] == day
        assert hours["forecast"].iloc[0] == expected


@pytest.mark.parametrize("statuses", [[], ["revised", "provisional"]])
def test_page_opens_with_a_live_log(tmp_path, monkeypatch, statuses):
    write_live_log(tmp_path, statuses)
    monkeypatch.setattr(summary, "LIVE_DIR", tmp_path)
    app = AppTest.from_file(str(APP_DIR / "streamlit_app.py"), default_timeout=30).run()
    assert not app.exception
    assert "Daily forecasts so far" in [item.value for item in app.header]
