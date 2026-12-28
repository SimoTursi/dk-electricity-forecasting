"""Tests for the daily job: the log only grows, and scores are fair."""

import duckdb
import pandas as pd
import pytest

from src import daily
from src.validation import hours_of_day

NOW = pd.Timestamp("2026-10-20 10:15", tz="Europe/Copenhagen")


def make_day(day="2026-10-21", created_at="2026-10-20T10:15+02:00", value=1500.0):
    hours = hours_of_day(pd.Timestamp(day))
    table = pd.DataFrame({"forecast": value, "baseline": value - 100}, index=hours)
    details = {
        "day": day,
        "created_at": created_at,
        "data_until": "2026-10-20T05:00:00+00:00",
        "level_ratio": 1.05,
        "unusual_data": False,
    }
    return table, details


def make_actuals(day="2026-10-21", version="Preliminary", value=1520.0):
    hours = hours_of_day(pd.Timestamp(day))
    return pd.DataFrame({"time_utc": hours, "actual": value, "version": version})


@pytest.fixture
def job(monkeypatch):
    """Replace the model and the database. Return the list of forecasts made."""
    calls = []

    def fake_forecast(now):
        calls.append(now)
        return make_day()

    monkeypatch.setattr(daily, "make_forecast", fake_forecast)
    monkeypatch.setattr(daily, "load_actuals", lambda hours: make_actuals().iloc[:0])
    return calls


def test_second_run_on_the_same_day_changes_nothing(tmp_path, job):
    daily.run(NOW, tmp_path)
    first = (tmp_path / "forecasts.csv").read_text()
    daily.run(NOW + pd.Timedelta(hours=3), tmp_path)
    assert (tmp_path / "forecasts.csv").read_text() == first
    assert len(job) == 1


def test_nothing_happens_before_ten(tmp_path, job):
    daily.run(NOW.replace(hour=9, minute=59), tmp_path)
    assert not job
    assert not list(tmp_path.iterdir())


def test_log_only_grows_and_refuses_the_same_day(tmp_path):
    daily.add_forecast(*make_day(), tmp_path)
    first = (tmp_path / "forecasts.csv").read_text()
    daily.add_forecast(*make_day("2026-10-22"), tmp_path)
    assert (tmp_path / "forecasts.csv").read_text().startswith(first)
    with pytest.raises(ValueError, match="already in the log"):
        daily.add_forecast(*make_day(value=9.0), tmp_path)


def test_scores_and_their_status(tmp_path):
    daily.add_forecast(*make_day(), tmp_path)
    log = daily.read_log(tmp_path)
    row = daily.score_days(log, make_actuals()).iloc[0]
    assert (row["model_error"], row["baseline_error"]) == (20.0, 120.0)
    assert row["status"] == "revised"
    assert row["before_bids_close"]
    provisional = daily.score_days(log, make_actuals(version="Initial"))
    assert provisional["status"].tolist() == ["provisional"]


def test_incomplete_days_are_not_scored(tmp_path):
    daily.add_forecast(*make_day("2026-10-25"), tmp_path)  # 25 hours
    log = daily.read_log(tmp_path)
    actuals = make_actuals("2026-10-25")
    assert len(daily.score_days(log, actuals.iloc[:24])) == 0
    assert len(daily.score_days(log, actuals)) == 1


def test_late_forecast_is_marked(tmp_path):
    daily.add_forecast(*make_day(created_at="2026-10-20T12:01+02:00"), tmp_path)
    scores = daily.score_days(daily.read_log(tmp_path), make_actuals())
    assert scores["before_bids_close"].tolist() == [False]


def test_actuals_are_read_only_for_the_forecast_hours(tmp_path):
    path = tmp_path / "test.duckdb"
    with duckdb.connect(str(path)) as connection:
        connection.execute(
            """
            CREATE TABLE consumption AS
            SELECT unnest(generate_series(TIMESTAMP '2026-10-19', TIMESTAMP '2026-10-23',
                                          INTERVAL 1 HOUR)) AS time_utc,
                   1500.0 AS consumption_mwh, 'Initial' AS version
            """
        )
    hours = pd.Series(hours_of_day(pd.Timestamp("2026-10-21")))
    actuals = daily.load_actuals(hours, path)
    assert actuals["time_utc"].tolist() == hours.tolist()
