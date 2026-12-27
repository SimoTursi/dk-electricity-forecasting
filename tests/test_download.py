"""Tests for the download step. They use fake responses, never the real API."""

import json
from types import SimpleNamespace

import pytest

from src import download


def make_row(time="2023-12-31T23:00:00", version="Final", area="DK2"):
    return {
        "TimeUTC": time,
        "TimeDK": time,
        "PriceArea": area,
        "Version": version,
        "GrossCon": 1500.0,
    }


def make_text(rows, total=None):
    return json.dumps({"total": len(rows) if total is None else total, "records": rows})


def fake_api(monkeypatch, responses):
    """Replace the API with a list of (status, text). Return the waits recorded."""
    queue = iter(responses)
    waits = []

    def fake_get(*args, **kwargs):
        status, text = next(queue)
        return SimpleNamespace(status_code=status, text=text)

    monkeypatch.setattr(download.requests, "get", fake_get)
    monkeypatch.setattr(download.time, "sleep", waits.append)
    return waits


def test_request_covers_one_utc_year():
    params = download.build_params(2023)
    assert params["start"] == "2023-01-01T00:00"
    assert params["end"] == "2024-01-01T00:00"
    assert params["timezone"] == "utc"


def test_rate_limit_waits_the_requested_time_then_succeeds(monkeypatch):
    message = "Rate limit is exceeded. Try again in 118 seconds."
    waits = fake_api(monkeypatch, [(429, message), (200, "ok")])
    assert download.fetch(2023) == "ok"
    assert waits == [119]


def test_fetch_gives_up_after_max_attempts(monkeypatch):
    fake_api(monkeypatch, [(500, "server error")] * download.MAX_ATTEMPTS)
    with pytest.raises(download.DownloadError, match="failed after"):
        download.fetch(2023)


def test_wrong_request_is_not_retried(monkeypatch):
    waits = fake_api(monkeypatch, [(400, "bad request")])
    with pytest.raises(download.DownloadError, match="HTTP 400"):
        download.fetch(2023)
    assert waits == []


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("not json", "unexpected response format"),
        (make_text([]), "no rows"),
        (make_text([make_row()], total=2), "API declares 2"),
        (make_text([{"TimeUTC": "2023-01-01T00:00:00"}]), "missing columns"),
        (make_text([make_row(area="DK1")]), "outside DK2"),
        (make_text([make_row(time="2022-12-31T23:00:00")]), "another year"),
    ],
)
def test_bad_responses_are_rejected(text, message):
    with pytest.raises(download.DownloadError, match=message):
        download.parse_records(text, 2023)


@pytest.mark.parametrize("last_version", ["Final", "Preliminary"])
def test_final_year_is_not_downloaded_again(monkeypatch, tmp_path, last_version):
    # The last UTC hour belongs to the next Danish year, so it may not be final
    rows = [make_row("2023-12-31T22:00:00"), make_row(version=last_version)]
    fake_api(monkeypatch, [(200, make_text(rows))])
    download.download_year(2023, tmp_path)
    # A second request would fail: the fake API has only one response
    download.download_year(2023, tmp_path)


def test_year_that_can_still_change_is_downloaded_again(monkeypatch, tmp_path):
    last = make_row()
    old = make_text([make_row("2023-12-31T22:00:00", version="Initial"), last])
    new = make_text([make_row("2023-12-31T22:00:00", version="Preliminary"), last])
    fake_api(monkeypatch, [(200, old), (200, new)])
    download.download_year(2023, tmp_path)
    download.download_year(2023, tmp_path)
    assert (tmp_path / "consumption_DK2_2023.json").read_text() == new
