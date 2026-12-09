import numpy as np
import pandas as pd
from prophet import Prophet
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.holtwinters import ExponentialSmoothing

"""Forecasting models shared by evaluation and production forecasts. 
   Each takes a training series and a horizon h and returns h predictions."""

# ---------- Models: each takes the training series, returns `h` predictions ----------

def forecast_prophet(train, h):
    df = pd.DataFrame({"ds": train.index, "y": train.values})
    model = Prophet(daily_seasonality=False, weekly_seasonality=True, yearly_seasonality=True)
    model.fit(df)
    future = model.make_future_dataframe(periods=h, include_history=False)
    return model.predict(future)["yhat"].values


def forecast_arima(train, h):
    return ARIMA(train.values, order=(5, 1, 2)).fit().forecast(h)


def forecast_holt_winters(train, h):
    model = ExponentialSmoothing(train.values, trend="add", seasonal="add", seasonal_periods=7)
    return model.fit().forecast(h)


def forecast_seasonal_naive(train, h):
    # Baseline: repeat the last 7 days
    return np.resize(train.values[-7:], h)


MODELS = {
    "prophet": forecast_prophet,
    "arima": forecast_arima,
    "holt_winters": forecast_holt_winters,
    "seasonal_naive": forecast_seasonal_naive,
}