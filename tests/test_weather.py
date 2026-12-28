"""Tests for the temperature forecasts: format, availability and no leakage."""

import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from src import weather
from src.download import DownloadError
from src.features import HISTORY_NEEDED, build_features
from src.validation import TIMEZONE, hours_of_day, last_known_hour

# Time for a weather model run to be computed and published (assumption, prudent)
PUBLICATION_MARGIN = pd.Timedelta(hours=8)


def make_text(values, unit="°C", offset=0):
    times = pd.date_range("2024-12-31 22:00", periods=len(values), freq="h")
    return json.dumps(
        {
            "utc_offset_seconds": offset,
            "hourly_units": {weather.VARIABLE: unit},
            "hourly": {
                "time": times.strftime("%Y-%m-%dT%H:%M").tolist(),
                weather.VARIABLE: values,
            },
        }
    )


@pytest.fixture
def series():
    """Invented consumption and temperature for 2024."""
    index = pd.date_range("2024-01-01", "2024-12-31 23:00", freq="h", tz="UTC")
    random = np.random.default_rng(42)
    consumption = pd.Series(1500 + random.normal(0, 20, len(index)), index=index)
    temperature = pd.Series(8 + random.normal(0, 3, len(index)), index=index)
    return consumption, temperature


def test_every_forecast_is_published_before_the_issue_time():
    for day in pd.date_range("2024-01-01", "2026-12-31"):
        published = hours_of_day(day)[-1] - weather.LEAD_TIME + PUBLICATION_MARGIN
        previous_day = (day - pd.Timedelta(days=1)).date()
        assert published <= pd.Timestamp(f"{previous_day} 10:00", tz=TIMEZONE)


def test_request_uses_the_48_hour_forecast_and_stops_at_tomorrow():
    params = weather.build_params(2026, today=date(2026, 12, 28))
    assert params["hourly"].endswith("previous_day2")
    assert params["end_date"] == "2026-12-29"
    assert weather.build_params(2024, date(2026, 12, 28))["start_date"] == "2024-02-05"


def test_missing_values_stay_missing():
    series = weather.parse_temperature(make_text([1.5, None]))
    assert series.iloc[0] == 1.5
    assert np.isnan(series.iloc[1])
    assert str(series.index.tz) == "UTC"


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        make_text([None, None]),
        make_text([1], "°F"),
        make_text([1], "°C", 3600),
    ],
)
def test_unusable_responses_are_rejected(text):
    with pytest.raises(DownloadError):
        weather.parse_temperature(text)


def test_complete_year_is_not_downloaded_again(tmp_path, monkeypatch):
    def no_request(*args):
        raise AssertionError("the API must not be called")

    (tmp_path / "temperature_DK2_2024.json").write_text(make_text([1.0, 2.0]))
    monkeypatch.setattr(weather, "request_text", no_request)
    weather.download_year(2024, date(2026, 12, 28), tmp_path)


@pytest.mark.parametrize("day", ["2024-05-10", "2024-03-31", "2024-10-27"])
def test_features_ignore_temperatures_after_the_target_day(series, day):
    consumption, temperature = series
    hours = hours_of_day(pd.Timestamp(day))
    changed = temperature.copy()
    changed.loc[changed.index > hours[-1]] = 99.0
    pd.testing.assert_frame_equal(
        build_features(consumption, hours, temperature),
        build_features(consumption, hours, changed),
    )


def test_training_and_forecast_rows_are_identical(series):
    consumption, temperature = series
    day = pd.Timestamp("2024-06-10")
    hours = hours_of_day(day)
    cut = last_known_hour(day)
    in_training = build_features(consumption, consumption.index, temperature)
    recent = consumption.loc[cut - HISTORY_NEEDED : cut]
    alone = build_features(recent, hours, temperature)
    pd.testing.assert_frame_equal(in_training.loc[hours], alone)
