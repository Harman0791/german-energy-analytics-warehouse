from prophet import Prophet
import pandas as pd
from analytics.db import get_engine

engine = get_engine()

# Load data from mart
query = """
    SELECT
      date,
      avg_germany
    FROM daily_average_prices
    ORDER BY date
"""
df = pd.read_sql(query, engine)
df = df.rename(columns={"date":"ds","avg_germany":"y"})

#Create and fit the prophet model
model = Prophet(
    daily_seasonality= False,
    weekly_seasonality= True,
    yearly_seasonality= True
)

model.fit(df)

# make a 30 day future dataframe
future = model.make_future_dataframe(periods=30)

#predict
forecast = model.predict(future)

#save the forecast
forecast.to_csv("data/forecasting/germany_forecast.csv",index=False)