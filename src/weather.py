"""Download past temperature and wind forecasts for Copenhagen from Open-Meteo.

Every value was forecast 48 hours before the hour it describes, by the European
weather model (ECMWF). So for each hour of day D it was already known at 10:00
Danish time on day D-1. Using measured weather instead would leak the future.
Run with: python -m src.weather
"""

import json
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd

from src.download import RAW_DIR, DownloadError, request_text, save_text

API_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
LATITUDE, LONGITUDE = 55.68, 12.57  # Copenhagen, used for the whole of DK2
WEATHER_MODEL = "ecmwf_ifs025"
LEAD_TIME = pd.Timedelta(hours=48)
FIRST_DAY = date(2024, 2, 5)  # start of the archive for this weather model
# Our name -> (name in the API, unit). "day2" means 48 hours before
VARIABLES = {
    "temperature": ("temperature_2m_previous_day2", "°C"),
    "wind": ("wind_speed_10m_previous_day2", "km/h"),
}


def build_params(name: str, year: int, today: date) -> dict[str, str]:
    """Return the API parameters for one UTC year, up to tomorrow at most."""
    return {
        "latitude": str(LATITUDE),
        "longitude": str(LONGITUDE),
        "hourly": VARIABLES[name][0],
        "models": WEATHER_MODEL,
        "start_date": max(FIRST_DAY, date(year, 1, 1)).isoformat(),
        "end_date": min(today + timedelta(days=1), date(year, 12, 31)).isoformat(),
        "timezone": "UTC",
    }


def parse(text: str, name: str) -> pd.Series:
    """Check a response and return its values, indexed by UTC time."""
    api_name, expected_unit = VARIABLES[name]
    try:
        payload = json.loads(text)
        times, values = payload["hourly"]["time"], payload["hourly"][api_name]
        unit = payload["hourly_units"][api_name]
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise DownloadError(f"{name}: unexpected response format") from error
    if unit != expected_unit or payload.get("utc_offset_seconds") != 0:
        raise DownloadError(f"{name}: expected {expected_unit} and UTC")
    index = pd.DatetimeIndex(times, name="time_utc").tz_localize("UTC")
    series = pd.Series(values, index=index, name=name, dtype=float)
    if series.isna().all():
        raise DownloadError(f"{name}: the API returned no values")
    return series


def download_year(name: str, year: int, today: date, raw_dir: Path = RAW_DIR) -> None:
    """Download one variable for one year, unless a complete copy is on disk."""
    path = raw_dir / f"{name}_DK2_{year}.json"
    if path.exists():
        saved = parse(path.read_text(), name).dropna()
        if saved.index[-1] == pd.Timestamp(f"{year}-12-31 23:00", tz="UTC"):
            print(f"{name} {year}: already complete, skipped")
            return

    text = request_text(API_URL, build_params(name, year, today), f"{name} {year}")
    series = parse(text, name)
    save_text(text, path)
    print(f"{name} {year}: {len(series)} hours, {series.isna().sum()} missing")


def load_weather(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Load the downloaded forecasts: one row per UTC hour, one column per variable."""
    columns = {}
    for name in VARIABLES:
        paths = sorted(raw_dir.glob(f"{name}_DK2_*.json"))
        if not paths:
            raise FileNotFoundError(f"No {name} data. Run `make download` first.")
        columns[name] = pd.concat([parse(path.read_text(), name) for path in paths])
    return pd.DataFrame(columns).asfreq("h")


def years_to_download(today: date) -> range:
    """Return the years up to tomorrow: on 31 December that includes the next year."""
    return range(FIRST_DAY.year, (today + timedelta(days=1)).year + 1)


def main() -> None:
    today = datetime.now(UTC).date()
    try:
        for name in VARIABLES:
            for year in years_to_download(today):
                download_year(name, year, today)
    except DownloadError as error:
        sys.exit(f"Download failed. {error}")


if __name__ == "__main__":
    main()
