"""Rolling backtest of the next-day model.

Tests the model month by month instead of on one period. For each month from
January 2026, the model is trained on all data before that month (expanding window)
and evaluated on that month only. This shows whether the improvement from day-ahead
fundamentals holds across periods.

Uses load_features, predict and MODELS from next_day_model, so the backtest always
tests exactly the model the pipeline runs.
"""

import pandas as pd
from sklearn.metrics import mean_absolute_error
from analytics.db import get_engine
from analytics.forecasting.next_day_model import load_features, predict, MODELS

FIRST_TEST_MONTH = "2026-01-01"
TABLE = "next_day_backtest"


def backtest_zone(zone, zone_df):
    rows = []
    months = pd.date_range(FIRST_TEST_MONTH, zone_df["date_local"].max(), freq="MS")
    for month_start in months:
        month_end = month_start + pd.offsets.MonthBegin(1)
        # expanding window: train on everything before the test month
        train = zone_df[zone_df["date_local"] < month_start]
        test = zone_df[(zone_df["date_local"] >= month_start)
                       & (zone_df["date_local"] < month_end)]
        if test.empty:
            continue
        y_test = test["price_eur_mwh"]

        mae = {"naive_24h": mean_absolute_error(y_test, test["price_lag_24h"])}
        for name, features in MODELS.items():
            mae[name] = mean_absolute_error(y_test, predict(train, test, features))

        for model_name, value in mae.items():
            rows.append({
                "bidding_zone": zone,
                "test_month": month_start.date(),
                "model": model_name,
                "mae": round(value, 2),
                "train_hours": len(train),
                "test_hours": len(test),
            })
        print(f"{zone:6} {month_start:%Y-%m}  done")
    return rows


def main():
    engine = get_engine()
    df = load_features(engine)

    rows = []
    for zone, zone_df in df.groupby("bidding_zone"):
        rows.extend(backtest_zone(zone, zone_df))
    results = pd.DataFrame(rows)

    # one row per zone and month, one column per model
    wide = results.pivot_table(index=["bidding_zone", "test_month"],
                               columns="model", values="mae")
    wide["gain_pct"] = (1 - wide["gbm_fundamentals"] / wide["gbm_prices"]) * 100

    print("\nImprovement from fundamentals per month (%):")
    print(wide["gain_pct"].unstack("bidding_zone").round(1))

    summary = wide.groupby("bidding_zone").agg(
        mae_naive=("naive_24h", "mean"),
        mae_prices=("gbm_prices", "mean"),
        mae_fundamentals=("gbm_fundamentals", "mean"),
        months=("gain_pct", "size"),
        months_better=("gain_pct", lambda s: int((s > 0).sum())),
        gain_min=("gain_pct", "min"),
        gain_median=("gain_pct", "median"),
    )
    print("\nSummary per zone (MAE in EUR/MWh, gain in %):")
    print(summary.round(1))

    results["created_at"] = pd.Timestamp.now(tz="UTC")
    results.to_sql(TABLE, engine, if_exists="replace", index=False)
    print(f"\nSaved {len(results)} rows to {TABLE}.")


if __name__ == "__main__":
    main()