import os
import pandas as pd
from dotenv import load_dotenv
from entsoe import EntsoePandasClient

load_dotenv(os.getenv("ENV_FILE", ".env"))

def to_hourly_utc(series,end):
    """ Shared cleaning for ENTSO-E time series:[start,end), UTC, hourly mean, no empty hours """
    # 1. Keep:[start,end): Api also returns teh end timestamp
    series = series[series.index < end]
    # 2. Convert to UTC: no DST gaps or duplicate hours
    series.index = series.index.tz_convert("UTC")
    # 3. 15-minute values --> hourly average
    series = series.resample("1h").mean().round(4)
    # 4. Drop hours without a value: missing data is no row in raw
    return series.dropna()

def to_rows(series,value_column, zone):
    """ Turn a cleaned series into rows: timestamp_utc. <value_column>,bidding_zone."""
    df = series.to_frame(value_column)
    df.index.name = "timestamp_utc"
    df = df.reset_index()
    df["bidding_zone"] = zone
    return df


def fetch_prices(client, zone, start, end):
    """Day-ahead prices for one bidding zone as hourly rows in UTC."""
    prices = client.query_day_ahead_prices(zone, start=start, end=end)
    return to_rows(to_hourly_utc(prices,end),"price_eur_mwh",zone)

def fetch_load_forecast(client,zone,start,end):
    """ Day ahead load forecast (MW) for one bidding zone as hourly rows in UTC."""
    load = client.query_load_forecast(zone, start=start,end=end)["Forecasted Load"]
    return to_rows(to_hourly_utc(load, end), "load_forecast_mw", zone) 

def fetch_wind_solar_forecast(client,zone,start,end):
    """ Day-ahead wind and solar forecast (MW) as hourly rows in UTC, one row per source."""
    ws = client.query_wind_and_solar_forecast(zone, start = start, end =end)
    frames = []
    for column in ws.columns:
        # "Wind Onshore" -> "wind_onshore"
        source = column.lower().replace(" ","_")
        rows = to_rows(to_hourly_utc(ws[column],end),"forecast_mw",zone)
        rows["source"] = source
        frames.append(rows)
    return pd.concat(frames,ignore_index=True)

if __name__ == "__main__":
    client = EntsoePandasClient(api_key=os.getenv("ENTSOE_API_KEY"),
                                timeout=60, retry_count=3, retry_delay=10)
    try:
        # Test 1: switch from hourly to 15-minute prices (1 Oct 2025)
        df = fetch_prices(client, "DE_LU",
                      pd.Timestamp("2025-09-29", tz="Europe/Berlin"),
                      pd.Timestamp("2025-10-03", tz="Europe/Berlin"))
        print("Test 1 rows:", len(df), "(expected 96)")

         # Test 2: autumn DST change (26 Oct 2025 has 25 hours)
        df = fetch_prices(client, "DE_LU",
                      pd.Timestamp("2025-10-25", tz="Europe/Berlin"),
                      pd.Timestamp("2025-10-27", tz="Europe/Berlin"))
        print("Test 2 rows:", len(df), "(expected 49)")
        # Test 3: the 31 Dec gap
        raw = client.query_day_ahead_prices(
            "DE_LU",
            start=pd.Timestamp("2023-12-30", tz="Europe/Berlin"),
            end=pd.Timestamp("2024-01-02", tz="Europe/Berlin"),
        )
        print(raw["2023-12-30 22:00":"2023-12-31 02:00"])
        print(df.head())
    # Test 4: load teh forecast over the autumn DST change (26 Oct 2025 has 25 hours)
        df = fetch_load_forecast(client,"DE_LU",
                             pd.Timestamp("2025-10-25", tz="Europe/Berlin"),
                             pd.Timestamp("2025-10-27", tz="Europe/Berlin"))
        print("Test 4 rows: ", len(df),"(expected 49)")
    # Test 5: wind/solar for Belgium (3 sources, mixed 15-min and hourly resolution)
        df = fetch_wind_solar_forecast(client, "BE",
                                       pd.Timestamp("2026-12-01", tz="Europe/Berlin"),
                                       pd.Timestamp("2026-12-08", tz="Europe/Berlin"))
        print("Test 5 rows:", len(df), "(expected 504)")
        print(df.groupby("source").size().to_dict())

    except Exception as e:
        # Never print the full message: it contains the URL with the API key
        print(f"Test failed: {type(e).__name__} (details hidden: they contain the API key)")