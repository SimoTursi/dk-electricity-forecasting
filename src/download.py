"""Download hourly DK2 consumption from Energi Data Service into data/raw/.

One JSON file per UTC year, saved exactly as the API returns it.
Run with: python -m src.download
"""

import json
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import requests

DATASET = "GenerationProdTypeExchange"
API_URL = f"https://api.energidataservice.dk/dataset/{DATASET}"
PRICE_AREA = "DK2"
COLUMNS = ["TimeUTC", "TimeDK", "PriceArea", "Version", "GrossCon"]
FIRST_YEAR = 2023
RAW_DIR = Path("data/raw")

MAX_ATTEMPTS = 5
TIMEOUT_SECONDS = 60
DEFAULT_WAIT_SECONDS = 120
SERVER_ERROR_WAIT_SECONDS = 10


class DownloadError(RuntimeError):
    """The data could not be downloaded, or the response is not usable."""


def build_params(year: int) -> dict[str, str]:
    """Return the API parameters for one UTC year (the end is excluded)."""
    return {
        "start": f"{year}-01-01T00:00",
        "end": f"{year + 1}-01-01T00:00",
        "timezone": "utc",  # without this, the API reads dates as Danish time
        "filter": json.dumps({"PriceArea": [PRICE_AREA]}),
        "columns": ",".join(COLUMNS),
        "sort": "TimeUTC asc",
        "limit": "0",  # 0 means all rows
    }


def rate_limit_wait(message: str) -> int:
    """Read the waiting time from a message like 'Try again in 118 seconds'."""
    match = re.search(r"(\d+) seconds", message)
    return int(match.group(1)) + 1 if match else DEFAULT_WAIT_SECONDS


def request_text(url: str, params: dict[str, str], label: str) -> str:
    """Call an API, retrying after rate limits and temporary errors."""
    problem = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = requests.get(url, params=params, timeout=TIMEOUT_SECONDS)
        except (requests.ConnectionError, requests.Timeout) as error:
            problem = f"network problem ({type(error).__name__})"
            wait = SERVER_ERROR_WAIT_SECONDS * attempt
        else:
            if response.status_code == 200:
                return response.text
            problem = f"HTTP {response.status_code}: {response.text[:200]}"
            if response.status_code == 429:
                wait = rate_limit_wait(response.text)
            elif response.status_code >= 500:
                wait = SERVER_ERROR_WAIT_SECONDS * attempt
            else:
                # Other errors mean the request is wrong: retrying is useless
                raise DownloadError(f"{label}: {problem}")

        if attempt < MAX_ATTEMPTS:
            print(f"{label}: {problem.strip()} -> waiting {wait} s", flush=True)
            time.sleep(wait)
    raise DownloadError(f"{label}: failed after {MAX_ATTEMPTS} attempts. {problem}")


def fetch(year: int) -> str:
    """Request one year of consumption."""
    return request_text(API_URL, build_params(year), str(year))


def save_text(text: str, path: Path) -> None:
    """Write a file in one move, so an interruption never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(text)
    temporary.replace(path)


def parse_records(text: str, year: int) -> list[dict]:
    """Check the structure of a response and return its rows."""
    try:
        payload = json.loads(text)
        records = payload["records"]
        total = payload["total"]
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise DownloadError(f"{year}: unexpected response format") from error

    if not records:
        raise DownloadError(f"{year}: the API returned no rows")
    if len(records) != total:
        raise DownloadError(f"{year}: got {len(records)} rows, API declares {total}")
    missing = set(COLUMNS) - set(records[0])
    if missing:
        raise DownloadError(f"{year}: missing columns {sorted(missing)}")
    if any(row["PriceArea"] != PRICE_AREA for row in records):
        raise DownloadError(f"{year}: found rows outside {PRICE_AREA}")
    if any(not row["TimeUTC"].startswith(str(year)) for row in records):
        raise DownloadError(f"{year}: found rows from another year")
    return records


def is_final(records: list[dict], year: int) -> bool:
    """Return True if the year is complete and its values are final.

    The last UTC hour is already the next year in Denmark. In the real data it can
    stay "Preliminary" when the rest of the year is "Final", so we ignore its version.
    """
    reaches_year_end = records[-1]["TimeUTC"] == f"{year}-12-31T23:00:00"
    return reaches_year_end and all(row["Version"] == "Final" for row in records[:-1])


def download_year(year: int, raw_dir: Path = RAW_DIR) -> None:
    """Download one year, unless a final copy is already on disk."""
    path = raw_dir / f"consumption_{PRICE_AREA}_{year}.json"
    if path.exists() and is_final(parse_records(path.read_text(), year), year):
        print(f"{year}: already final, skipped")
        return

    text = fetch(year)
    records = parse_records(text, year)

    save_text(text, path)
    print(
        f"{year}: {len(records)} rows, "
        f"{records[0]['TimeUTC']} to {records[-1]['TimeUTC']} UTC -> {path}",
        flush=True,
    )


def main() -> None:
    try:
        for year in range(FIRST_YEAR, datetime.now(UTC).year + 1):
            download_year(year)
    except DownloadError as error:
        sys.exit(f"Download failed. {error}")


if __name__ == "__main__":
    main()
