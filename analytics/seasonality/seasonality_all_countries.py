import pandas as pd
from statsmodels.tsa.seasonal import STL
from analytics.db import get_engine

engine = get_engine()

def run_stl(country, column):
    df = pd.read_sql(f"""
        SELECT date, {column}
        FROM daily_average_prices
        ORDER BY date
    """, engine)

    df = df.set_index("date")

    stl = STL(df[column], period=7)
    result = stl.fit()

    components = pd.DataFrame({
        "date": df.index,
        "trend": result.trend,
        "seasonal": result.seasonal,
        "residual": result.resid
    })

    components.to_sql(f"{country}_seasonality", engine, if_exists="replace", index=False)
    print(f"{country.capitalize()} seasonality saved.")

def main():
    run_stl("germany", "avg_germany")
    run_stl("france", "avg_france")
    run_stl("spain", "avg_spain")
    run_stl("belgium", "avg_belgium")

if __name__ == "__main__":
    main()
