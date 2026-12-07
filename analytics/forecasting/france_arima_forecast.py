import pandas as pd
from statsmodels.tsa.arima.model import ARIMA
from analytics.db import get_engine

engine = get_engine()


query = """
    SELECT
        date,
        avg_france
    FROM daily_average_prices
    ORDER BY date
"""
df = pd.read_sql(query, engine)
df = df.set_index("date")

# ARIMA(p,d,q) — you can tune these later
model = ARIMA(df["avg_france"], order=(5, 1, 2))
fit = model.fit()

forecast_values = fit.forecast(steps=30)

#Create proper dataframe
forecast_df = pd.DataFrame({
    "date" :pd.date_range(start=df.index[-1] + pd.Timedelta(days=1), periods=30, freq="D"),
    "forecast": forecast_values.values
})

# Save forecast
forecast_df.to_csv("data/forecasting/france_forecast.csv")
print("France Forecast Saved Correctly")
