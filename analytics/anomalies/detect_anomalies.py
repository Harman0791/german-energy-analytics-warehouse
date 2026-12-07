import pandas as pd
from analytics.db import get_engine

engine = get_engine()


def detect():
    df = pd.read_sql("""
        SELECT date, residual
        FROM germany_seasonality
        ORDER BY date
    """, engine)

    threshold = df["residual"].std() * 3
    df["anomaly_flag"] = df["residual"].abs() > threshold

    # Write to a NEW table, not the dbt view
    df.to_sql("anomalies_python", engine, if_exists="replace", index=False)
    print("Anomalies detected and saved to anomalies_python.")

if __name__ == "__main__":
    detect()
