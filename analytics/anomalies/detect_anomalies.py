import pandas as pd
from analytics.db import get_engine

engine = get_engine()

COUNTRIES = ["germany","france","spain","belgium"]
def detect():
    results = []
    for country in COUNTRIES:
        df = pd.read_sql(f"""
            SELECT date, residual
            FROM {country}_seasonality
            ORDER BY date
        """, engine)

        # A day is an anomaly if its residual is more than 3 standard deviations from 0
        threshold = df["residual"].std() * 3
        df["anomaly_flag"] = df["residual"].abs() > threshold
        df["country"] = country

        results.append(df)

    # One long table for all countries
    out = pd.concat(results, ignore_index=True)
    out.to_sql("anomalies_daily_stl", engine, if_exists="replace", index=False)
    print(f"Anomalies detected for {len(COUNTRIES)} countries and saved to anomalies_daily_stl.")

if __name__ == "__main__":
    detect()
