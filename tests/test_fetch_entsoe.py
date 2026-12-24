"""Unit tests for the shared cleaning helpers in fetch_entsoe.py.

No API calls: each test builds a small pandas Series by hand, runs the helper
and checks the result.
"""

import pandas as pd

from analytics.ingestion.fetch_entsoe import to_hourly_utc, to_rows

BERLIN = "Europe/Berlin"


def make_series(start, values, freq="15min"):
    """A Series in Berlin time, like the ENTSO-E client returns it."""
    index = pd.date_range(start, periods=len(values), freq=freq, tz=BERLIN)
    return pd.Series(values, index=index, dtype="float64")


# ---------- to_hourly_utc ----------

def test_quarter_hours_are_averaged_to_one_hour():
    series = make_series("2026-01-01 00:00", [10, 20, 30, 40])
    end = pd.Timestamp("2026-01-02", tz=BERLIN)

    result = to_hourly_utc(series, end)

    assert len(result) == 1
    assert result.iloc[0] == 25.0


def test_result_is_in_utc():
    series = make_series("2026-01-01 00:00", [10, 20, 30, 40])
    end = pd.Timestamp("2026-01-02", tz=BERLIN)

    result = to_hourly_utc(series, end)

    assert str(result.index.tz) == "UTC"
    # 00:00 in Berlin (winter, UTC+1) is 23:00 UTC on the previous day
    assert result.index[0] == pd.Timestamp("2025-12-31 23:00", tz="UTC")


def test_end_is_exclusive():
    series = make_series("2026-01-01 00:00", [10, 20, 30], freq="1h")
    end = pd.Timestamp("2026-01-01 02:00", tz=BERLIN)

    result = to_hourly_utc(series, end)

    # the value at 02:00 belongs to the next chunk, not to this one
    assert len(result) == 2


def test_hours_without_data_are_dropped():
    index = pd.DatetimeIndex(["2026-01-01 00:00", "2026-01-01 02:00"]).tz_localize(BERLIN)
    series = pd.Series([10.0, 30.0], index=index)
    end = pd.Timestamp("2026-01-02", tz=BERLIN)

    result = to_hourly_utc(series, end)

    # missing = no row: 01:00 must not appear as NaN
    assert len(result) == 2
    assert not result.isna().any()


def test_autumn_clock_change_gives_25_unique_hours():
    # 25 Oct 2026: clocks go back, so the local day has 25 hours
    series = make_series("2026-10-25 00:00", list(range(25)), freq="1h")
    end = pd.Timestamp("2026-10-26", tz=BERLIN)

    result = to_hourly_utc(series, end)

    assert len(result) == 25
    assert result.index.is_unique


def test_values_are_rounded_to_4_decimals():
    series = make_series("2026-01-01 00:00", [1 / 3] * 4)
    end = pd.Timestamp("2026-01-02", tz=BERLIN)

    result = to_hourly_utc(series, end)

    assert result.iloc[0] == 0.3333


# ---------- to_rows ----------

def test_to_rows_builds_the_raw_table_layout():
    index = pd.date_range("2026-01-01", periods=2, freq="1h", tz="UTC")
    series = pd.Series([50.0, 60.0], index=index)

    rows = to_rows(series, "price_eur_mwh", "DE_LU")

    assert list(rows.columns) == ["timestamp_utc", "price_eur_mwh", "bidding_zone"]
    assert len(rows) == 2
    assert (rows["bidding_zone"] == "DE_LU").all()