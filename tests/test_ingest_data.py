"""Unit tests for the loader logic in ingest_data.py.

No database and no API: create_table_sql only builds a string, and fetch_with_retry
gets a fake fetch function that fails on purpose. time.sleep is replaced, so the
retry tests don't wait.
"""

import pandas as pd
import pytest
from entsoe.exceptions import NoMatchingDataError
from requests.exceptions import ConnectionError, HTTPError

from analytics.ingestion import ingest_data
from analytics.ingestion.ingest_data import DATASETS, create_table_sql, fetch_with_retry

ROWS = pd.DataFrame({"price_eur_mwh": [50.0]})


def dataset(table):
    """The real config entry for a table, so the tests check the actual DATASETS."""
    return next(d for d in DATASETS if d["table"] == table)


# ---------- create_table_sql ----------

def test_table_without_extra_keys():
    sql = create_table_sql(dataset("raw_dayahead_prices"))

    assert "CREATE TABLE IF NOT EXISTS raw_dayahead_prices" in sql
    assert "price_eur_mwh NUMERIC" in sql
    assert "PRIMARY KEY (timestamp_utc, bidding_zone)" in sql


def test_extra_key_becomes_column_and_part_of_primary_key():
    # Regression test: once the template forgot {extra_key_list}, and loading
    # wind/solar failed with a UniqueViolation (solar and wind share a timestamp).
    sql = create_table_sql(dataset("raw_wind_solar_forecast"))

    assert "source TEXT NOT NULL," in sql
    assert "PRIMARY KEY (timestamp_utc, bidding_zone, source)" in sql


def test_every_dataset_is_complete():
    for d in DATASETS:
        assert d["table"].startswith("raw_")
        assert d["value_column"]
        assert callable(d["fetch"])


# ---------- fetch_with_retry ----------

class FakeFetch:
    """Raises the given errors one after another, then returns ROWS."""

    def __init__(self, *errors):
        self.errors = list(errors)
        self.calls = 0

    def __call__(self, client, zone, start, end):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return ROWS


@pytest.fixture
def waits(monkeypatch):
    """Replace time.sleep: record the wait times instead of waiting."""
    recorded = []
    monkeypatch.setattr(ingest_data.time, "sleep", recorded.append)
    return recorded


def test_success_on_first_try(waits):
    fetch = FakeFetch()

    result = fetch_with_retry(fetch, None, "DE_LU", None, None)

    assert result is ROWS
    assert fetch.calls == 1
    assert waits == []


def test_temporary_errors_are_retried_with_growing_waits(waits):
    fetch = FakeFetch(HTTPError(), ConnectionError())

    result = fetch_with_retry(fetch, None, "DE_LU", None, None)

    assert result is ROWS
    assert fetch.calls == 3
    assert waits == [30, 60]


def test_no_data_returns_empty_frame_without_retry(waits):
    fetch = FakeFetch(NoMatchingDataError())

    result = fetch_with_retry(fetch, None, "DE_LU", None, None)

    assert result.empty
    assert fetch.calls == 1
    assert waits == []


def test_gives_up_after_the_last_attempt(waits):
    fetch = FakeFetch(*[ConnectionError() for _ in range(5)])

    with pytest.raises(ConnectionError):
        fetch_with_retry(fetch, None, "DE_LU", None, None)

    assert fetch.calls == 5
    assert waits == [30, 60, 90, 120]


def test_other_errors_are_not_retried(waits):
    fetch = FakeFetch(ValueError("bug in our own code"))

    with pytest.raises(ValueError):
        fetch_with_retry(fetch, None, "DE_LU", None, None)

    assert fetch.calls == 1


def test_api_key_never_appears_in_the_log(waits, capsys):
    fetch = FakeFetch(HTTPError("599 for url: ...?securityToken=SECRET123"))

    fetch_with_retry(fetch, None, "DE_LU", None, None)

    output = capsys.readouterr().out
    assert "HTTPError" in output
    assert "SECRET123" not in output