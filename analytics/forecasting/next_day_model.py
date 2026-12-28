"""Next-day hourly price model (E5).

Compares four ways to predict tomorrow's hourly day-ahead price per bidding zone:
  naive_168h        same hour one week earlier (seasonal naive baseline)
  naive_24h         same hour one day earlier
  gbm_prices        gradient boosting on price changes + calendar
  gbm_fundamentals  same, plus day-over-day changes in load / wind / solar / residual load

The models predict the CHANGE from yesterday's price, not the price level:
the price per GW of residual load shifts over the years (fuel prices), and a
tree model trained on absolute levels can't follow such shifts. Yesterday's
price already carries the current level, so the model only learns the change.

All inputs are known before the day-ahead auction closes (see ml_next_day_features).
gbm_prices vs gbm_fundamentals shows what the second data source adds.
"""

import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error
from analytics.db import get_engine

TEST_START = "2026-07-01"   # train on earlier days, test from this local date on
TABLE = "next_day_model_evaluation"

PRICE_FEATURES = ["price_change_week", "hour_local", "weekday",
                  "is_non_working_day", "prev_day_non_working"]
FUNDAMENTAL_FEATURES = ["load_change", "solar_change", "wind_change", "residual_load_change"]

MODELS = {
    "gbm_prices": PRICE_FEATURES,
    "gbm_fundamentals": PRICE_FEATURES + FUNDAMENTAL_FEATURES,
}


def load_features(engine):
    df = pd.read_sql(
        "SELECT * FROM ml_next_day_features ORDER BY bidding_zone, timestamp_utc",
        engine,
        parse_dates=["date_local"],
    )
    df[["hour_local", "weekday"]] = df[["hour_local", "weekday"]].astype(int)

    # Day-over-day changes: everything relative to the same hour yesterday.
    df["target_change"] = df["price_eur_mwh"] - df["price_lag_24h"]
    df["price_change_week"] = df["price_lag_24h"] - df["price_lag_168h"]
    df["load_change"] = df["load_forecast_mw"] - df["load_forecast_lag_24h"]
    df["solar_change"] = df["solar_mw"] - df["solar_lag_24h"]
    df["wind_change"] = df["wind_mw"] - df["wind_lag_24h"]
    df["residual_load_change"] = df["residual_load_mw"] - df["residual_load_lag_24h"]

    # Gap-filled hours are approximations: keep them out of training and evaluation.
    return df[~df["has_imputed_values"]]


def predict(train,test,features):
    """ Train on `train` and return price forecasts for `test`.

    The model predicts the change from yesterday's price, so the forecast is
    yesterday's price + predicted change. Shared by the evaluation in this file
    and by the rolling backtest, so both always test the same model.
    """
    model = HistGradientBoostingRegressor(
        loss ="absolute_error", max_iter= 300,learning_rate=0.05,random_state=42
    )
    model.fit(train[features], train["target_change"])
    return test["price_lag_24h"] + model.predict(test[features])

def evaluate_zone(zone_df):
    """ Time-based split: the model never sees any hour from the test period """
    train = zone_df[zone_df["date_local"] < TEST_START]
    test = zone_df[zone_df["date_local"] >= TEST_START]
    y_test = test["price_eur_mwh"]

    mae = {
        "naive_168h": mean_absolute_error(y_test, test["price_lag_168h"]),
        "naive_24h": mean_absolute_error(y_test, test["price_lag_24h"]),
    }
    for name,features in MODELS.items():
        mae[name] = mean_absolute_error(y_test,predict(train,test,features))
    return mae, len(train), len(test)


def main():
    engine = get_engine()
    df = load_features(engine)

    rows = []
    for zone, zone_df in df.groupby("bidding_zone"):
        mae, n_train, n_test = evaluate_zone(zone_df)
        for model_name, value in mae.items():
            rows.append({
                "bidding_zone": zone,
                "model": model_name,
                "mae": round(value, 2),
                "train_hours": n_train,
                "test_hours": n_test,
                "test_start": TEST_START,
            })
        print(f"{zone:6} done  (train {n_train} h, test {n_test} h)")

    results = pd.DataFrame(rows)
    table = results.pivot(index="model", columns="bidding_zone", values="mae")
    print("\nNext-day MAE (EUR/MWh) - lower is better:")
    print(table)

    gain = (1 - table.loc["gbm_fundamentals"] / table.loc["gbm_prices"]) * 100
    print("\nImprovement from fundamentals (%):")
    print(gain.round(1))

    results["created_at"] = pd.Timestamp.now(tz="UTC")
    results.to_sql(TABLE, engine, if_exists="replace", index=False)
    print(f"\nSaved {len(results)} rows to {TABLE}.")


if __name__ == "__main__":
    main()