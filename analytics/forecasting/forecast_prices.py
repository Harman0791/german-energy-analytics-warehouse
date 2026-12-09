""" Production forecasts: daily average price for teh next 30 days per country is 
    written to price_forecasts table """

import pandas as pd
from analytics.db import get_engine
from analytics.forecasting.models import MODELS 

HORIZON = 30 # days to forecast
TABLE = "price_forecasts"
COUNTRIES = { "germany":"avg_germany", "france":"avg_france",
             "spain":"avg_spain", "belgium": "avg_belgium"}
MODEL_PER_COUNTRY = { "germany":"prophet","france":"arima",
                     "spain":"holt_winters", "belgium":"prophet"}

def main():
    engine = get_engine()
    columns = ", ".join(COUNTRIES.values())
    df = pd.read_sql(
        f" SELECT date, {columns} FROM daily_average_prices ORDER BY date",
        engine,
        parse_dates=["date"],
    ).set_index("date")

    # The forecast starts teh day after the last day with data
    dates = pd.date_range(start=df.index.max() + pd.Timedelta(days=1),
                          periods=HORIZON, freq="D")
    results=[]
    for country, column in COUNTRIES.items():
        model_name = MODEL_PER_COUNTRY[country]
        predictions = MODELS[model_name](df[column],HORIZON)
        results.append(pd.DataFrame({
            "date":dates,
            "country":country,
            "model":model_name,
            "forecast":predictions
        }))
        print(f"{country:8} {model_name:15} done")

    out = pd.concat(results, ignore_index=True)
    out["created_at"] = pd.Timestamp.now(tz='UTC')
    out.to_sql(TABLE, engine, if_exists="replace", index=False)
    print(f"Saved {len(out)} forecast rows to {TABLE}.")

if __name__ == "__main__":
    main()

