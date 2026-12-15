import argparse
import os
import time

import pandas as pd
import sqlalchemy as sa
from entsoe import EntsoePandasClient
from entsoe.exceptions import NoMatchingDataError
from requests.exceptions import ConnectionError, HTTPError, Timeout

from analytics.db import get_engine
from analytics.ingestion.fetch_entsoe import fetch_load_forecast, fetch_prices, fetch_wind_solar_forecast

ZONES = ["DE_LU", "FR", "ES", "BE"]
START = pd.Timestamp("2023-01-01", tz="Europe/Berlin")

# One entry per raw table. Adding a dataset = adding one entry here.
DATASETS = [
    {"table": "raw_dayahead_prices", "value_column": "price_eur_mwh",    "fetch": fetch_prices},
    {"table": "raw_load_forecast",   "value_column": "load_forecast_mw", "fetch": fetch_load_forecast},
    {"table": "raw_wind_solar_forecast", "value_column": "forecast_mw",
          "extra_keys": ["source"], "fetch": fetch_wind_solar_forecast},
]

# Table names cannot be SQL parameters, so they are filled in with .format().
# This is safe because they only ever come from DATASETS above, never from user input.
CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS {table} (
    timestamp_utc  TIMESTAMPTZ NOT NULL,
    bidding_zone   TEXT        NOT NULL, {extra_columns}
    {value_column} NUMERIC,
    loaded_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (timestamp_utc, bidding_zone{extra_key_list})
);
"""

WATERMARK = "SELECT MAX(timestamp_utc) FROM {table} WHERE bidding_zone = :zone;"

DELETE_RANGE = """
DELETE FROM {table}
WHERE bidding_zone = :zone
  AND timestamp_utc >= :start
  AND timestamp_utc <  :end;
"""


def load_chunk(engine, df, table, zone, start, end):
    """One transaction: delete the range, then insert it fresh (idempotent)."""
    with engine.begin() as conn:
        conn.execute(sa.text(DELETE_RANGE.format(table=table)),
                     {"zone": zone, "start": start, "end": end})
        df.to_sql(table, conn, if_exists="append", index=False)


def get_watermark(engine, table, zone):
    """Return the last loaded hour for a zone, or None if the zone has no data yet."""
    with engine.connect() as conn:
        return conn.execute(sa.text(WATERMARK.format(table=table)), {"zone": zone}).scalar()


def fetch_with_retry(fetch, client, zone, start, end, attempts=5):
    """Call a fetch function; retry API failures with growing waits (backoff)."""
    for attempt in range(1, attempts + 1):
        try:
            return fetch(client, zone, start, end)
        except NoMatchingDataError:
            # The source has nothing for this period: return no rows
            return pd.DataFrame()
        except (HTTPError, ConnectionError, Timeout) as error:
            if attempt == attempts:
                raise
            wait = 30 * attempt
            # Print only the error type: the full message contains the API key
            print(f"   attempt {attempt} failed ({type(error).__name__}), "
                  f"retrying in {wait}s ...", flush=True)
            time.sleep(wait)

def create_table_sql(dataset):
    """CREATE TABLE for a dataset; extra key columns (like source) join the primary key."""
    keys = dataset.get("extra_keys", [])
    extra_columns = "".join(f"\n    {key} TEXT NOT NULL," for key in keys)
    extra_key_list = "".join(f", {key}" for key in keys)
    return CREATE_TABLE.format(table=dataset["table"], value_column=dataset["value_column"],
                               extra_columns=extra_columns, extra_key_list=extra_key_list)


def ingest(full=False):
    engine = get_engine()
    client = EntsoePandasClient(
        api_key=os.getenv("ENTSOE_API_KEY"),
        timeout=60,        # give up on a request after 60 seconds
        retry_count=3,     # then try again, up to 3 times
        retry_delay=10,    # wait 10 seconds between tries
    )
    end = pd.Timestamp.now(tz="Europe/Berlin").normalize()  # today 00:00 -> data until yesterday
    print(f"Mode: {'full' if full else 'incremental'}", flush=True)

    for dataset in DATASETS:
        table = dataset["table"]
        with engine.begin() as conn:
            conn.execute(sa.text(create_table_sql(dataset)))
        print(f"--- {table} ---", flush=True)

        for zone in ZONES:
            # Where to start: full history, or 7 days before the last loaded hour.
            # An empty table has no watermark, so it loads from START automatically.
            watermark = None if full else get_watermark(engine, table, zone)
            if watermark is None:
                start = START
            else:
                start = pd.Timestamp(watermark).tz_convert("Europe/Berlin").normalize() - pd.DateOffset(days=7)
            print(f"{zone}: loading from {start.date()}", flush=True)

            chunk_start = start
            while chunk_start < end:
                # Load one month at a time
                chunk_end = min(chunk_start + pd.DateOffset(months=1), end)
                df = fetch_with_retry(dataset["fetch"], client, zone, chunk_start, chunk_end)
                if df.empty:
                    # Never delete existing rows because the source returned nothing
                    print(f"   {chunk_start.date()} to {chunk_end.date()}: no data, existing rows kept", flush=True)
                else:
                    load_chunk(engine, df, table, zone, chunk_start, chunk_end)
                    print(f"   {chunk_start.date()} to {chunk_end.date()}: {len(df)} rows", flush=True)
                chunk_start = chunk_end


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load ENTSO-E data into the raw tables")
    parser.add_argument("--full", action="store_true",
                        help="reload all data since 2023 instead of from the watermark")
    args = parser.parse_args()
    ingest(full=args.full)