import pandas as pd
from analytics.db import get_engine

engine = get_engine()
TABLE = "volatility_by_hour_of_day"

def calc():
    df = pd.read_sql("""
        SELECT date, hour_of_day, france, germany, belgium, spain,
               france_prev, germany_prev
        FROM hourly_price_trends
        ORDER BY date, hour_of_day
    """, engine)

    numeric_cols = ["france", "germany", "belgium", "spain",
                    "france_prev", "germany_prev"]

    vol = df.groupby("hour_of_day")[numeric_cols].std().reset_index()

    # FIX: write to a NEW table, not the dbt view
    vol.to_sql(TABLE, engine, if_exists="replace", index=False)

    print(f"Volatility calculated and saved to {TABLE}")

if __name__ == "__main__":
    calc()
