"""Tests for the weather forecasts: format, availability and no leakage."""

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


API_NAME = weather.VARIABLES["temperature"][0]


def make_text(values, unit="°C", offset=0):
    times = pd.date_range("2024-12-31 22:00", periods=len(values), freq="h")
    return json.dumps(
        {
            "utc_offset_seconds": offset,
            "hourly_units": {API_NAME: unit},
            "hourly": {
                "time": times.strftime("%Y-%m-%dT%H:%M").tolist(),
                API_NAME: values,
            },
        }
    )


@pytest.fixture
def series():
    """Invented consumption and weather for 2024."""
    index = pd.date_range("2024-01-01", "2024-12-31 23:00", freq="h", tz="UTC")
    random = np.random.default_rng(42)
    consumption = pd.Series(1500 + random.normal(0, 20, len(index)), index=index)
    forecasts = pd.DataFrame(
        {
            "temperature": 8 + random.normal(0, 3, len(index)),
            "wind": 15 + random.normal(0, 3, len(index)),
        },
        index=index,
    )
    return consumption, forecasts


def test_every_forecast_is_published_before_the_issue_time():
    for day in pd.date_range("2024-01-01", "2026-12-31"):
        published = hours_of_day(day)[-1] - weather.LEAD_TIME + PUBLICATION_MARGIN
        previous_day = (day - pd.Timedelta(days=1)).date()
        assert published <= pd.Timestamp(f"{previous_day} 10:00", tz=TIMEZONE)


def test_request_uses_the_48_hour_forecast_and_stops_at_tomorrow():
    today = date(2026, 12, 28)
    for name in weather.VARIABLES:
        params = weather.build_params(name, 2026, today)
        assert params["hourly"].endswith("previous_day2")
        assert params["end_date"] == "2026-12-29"
        first_year = weather.build_params(name, 2024, today)
        assert first_year["start_date"] == "2024-02-05"


def test_next_year_is_downloaded_on_the_last_day_of_the_year():
    """On 31 December, the hours of 1 January are needed."""
    assert max(weather.years_to_download(date(2026, 12, 30))) == 2026
    last_day = date(2026, 12, 31)
    assert max(weather.years_to_download(last_day)) == 2027
    params = weather.build_params("wind", 2027, last_day)
    assert (params["start_date"], params["end_date"]) == ("2027-01-01", "2027-01-01")


def test_missing_values_stay_missing():
    series = weather.parse(make_text([1.5, None]), "temperature")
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
        weather.parse(text, "temperature")


def test_complete_year_is_not_downloaded_again(tmp_path, monkeypatch):
    def no_request(*args):
        raise AssertionError("the API must not be called")

    (tmp_path / "temperature_DK2_2024.json").write_text(make_text([1.0, 2.0]))
    monkeypatch.setattr(weather, "request_text", no_request)
    weather.download_year("temperature", 2024, date(2026, 12, 28), tmp_path)


@pytest.mark.parametrize("day", ["2024-05-10", "2024-03-31", "2024-10-27"])
def test_features_ignore_weather_after_the_target_day(series, day):
    consumption, forecasts = series
    hours = hours_of_day(pd.Timestamp(day))
    changed = forecasts.copy()
    changed.loc[changed.index > hours[-1]] = 99.0
    assert (changed != forecasts).any().all()
    pd.testing.assert_frame_equal(
        build_features(consumption, hours, forecasts),
        build_features(consumption, hours, changed),
    )


def test_training_and_forecast_rows_are_identical(series):
    consumption, forecasts = series
    day = pd.Timestamp("2024-06-10")
    hours = hours_of_day(day)
    cut = last_known_hour(day)
    in_training = build_features(consumption, consumption.index, forecasts)
    recent = consumption.loc[cut - HISTORY_NEEDED : cut]
    alone = build_features(recent, hours, forecasts)
    pd.testing.assert_frame_equal(in_training.loc[hours], alone)
