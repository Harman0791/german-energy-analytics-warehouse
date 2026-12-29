# European Day-Ahead Electricity Price Warehouse

An end-to-end data engineering project for the day-ahead electricity markets of
**Germany-Luxembourg, France, Spain and Belgium**. It ingests hourly prices plus
day-ahead **load and wind/solar forecasts** from the ENTSO-E Transparency Platform,
models them in a tested **dbt star schema** on PostgreSQL, and runs forecasting,
anomaly detection and a **next-day price model** on top. The pipeline is orchestrated
with **Prefect**, runs **daily in Azure via GitHub Actions**, and feeds a
**Power BI** dashboard. Locally, everything starts with **one Docker command**.

![Prefect pipeline run](docs/images/prefect_pipeline_run.jpg)

## Tech stack

| Layer | Tools |
|---|---|
| Ingestion | Python, ENTSO-E API (`entsoe-py`), pandas |
| Warehouse | PostgreSQL (Docker locally, Azure Database for PostgreSQL in the cloud) |
| Transformation & tests | dbt (with `dbt_utils`), pytest |
| Orchestration | Prefect 3 |
| Scheduling / CI | GitHub Actions (daily run against Azure) |
| Analytics & ML | scikit-learn (gradient boosting), Prophet, ARIMA, Holt-Winters, STL (`statsmodels`) |
| BI | Power BI Desktop |
| Packaging | Docker, Docker Compose |

## Architecture

```
ENTSO-E API
    │  prices, load forecasts, wind/solar forecasts
    │  UTC, hourly, incremental + idempotent loads
    ▼
raw_dayahead_prices · raw_load_forecast · raw_wind_solar_forecast   (raw layer)
    ▼
staging models                          (dbt: typed, cleaned)
    ▼
int_prices_hourly_filled                (complete hourly grid, gaps flagged)
int_fundamentals_hourly                 (wind/solar pivot + load)
    ▼
fct_dayahead_prices ─┬─ dim_country     (dbt star schema)
fct_fundamentals_hourly ┴─ dim_date
    ▼
marts: daily prices, fundamentals, ml_next_day_features, anomalies,
       weekday_weekend_prices, volatility, ...
    ▼
Python analytics: 30-day forecasts, next-day model, seasonality, anomaly detection
    ▼
Power BI dashboard
```

Everything runs as one Prefect flow:
`ingest → dbt build → evaluation → 30-day forecasts → next-day model → seasonality → anomalies → volatility`.
GitHub Actions starts it every day against the Azure database.

## Quick start

Requirements: Docker Desktop and a free ENTSO-E API token ([register here](https://transparency.entsoe.eu/), then request API access).

```bash
git clone https://github.com/Harman0791/german-energy-analytics-warehouse.git
cd german-energy-analytics-warehouse
cp .env.example .env          # then add your ENTSO-E token

docker compose up -d db prefect
docker compose up pipeline
```

- The first run on an empty database automatically loads the full history since 2023 (~20 minutes).
- Prefect UI: http://localhost:4200
- PostgreSQL: `localhost:5433` (credentials from `.env`)
- Run the unit tests (no database or API key needed): `pytest`

### Running against Azure

The same code runs locally, in Docker, or against Azure Database for PostgreSQL; only the
settings change:

- `ENV_FILE` selects the settings file (`.env` for local, `.env.azure` for Azure). The
  Prefect flow loads it, so every step, including dbt, uses the same settings.
- `POSTGRES_SSLMODE=require` for Azure (encrypted connections), `prefer` locally.

A GitHub Actions workflow (`.github/workflows/daily-pipeline.yml`) runs the pipeline daily:

1. Log in to Azure with a service principal scoped to the project's resource group only
2. Add a firewall rule for the runner's current IP
3. Run the Prefect flow (incremental load, dbt build, analytics)
4. Remove the firewall rule again, even if the pipeline failed

Credentials live in GitHub Secrets, non-secret settings in GitHub Variables; nothing
secret is stored in the repository.

## Data model

| Model | Grain | Purpose |
|---|---|---|
| `raw_dayahead_prices` | timestamp_utc × bidding_zone | Prices exactly as the API delivered them |
| `raw_load_forecast` | timestamp_utc × bidding_zone | Day-ahead load forecast |
| `raw_wind_solar_forecast` | timestamp_utc × bidding_zone × source | Day-ahead solar, wind onshore and offshore forecasts (long format) |
| `stg_*` | as raw | Cleaned and typed; local date/hour added for prices |
| `int_prices_hourly_filled` | timestamp_utc × bidding_zone | Complete hourly price grid; gaps filled from the same hour a week earlier (`is_imputed`) |
| `int_fundamentals_hourly` | timestamp_utc × bidding_zone | Wind/solar pivoted per source and joined with load |
| `fct_dayahead_prices` | timestamp_utc × bidding_zone | Price fact table |
| `fct_fundamentals_hourly` | timestamp_utc × bidding_zone | Complete grid of load, solar, wind and **residual load** (load − solar − wind); gaps filled from 1–3 weeks earlier (`is_imputed`) |
| `dim_country` | bidding_zone | From a dbt seed |
| `dim_date` | date | Generated date spine (year, month, weekday, weekend flag) |
| `ml_next_day_features` | timestamp_utc × bidding_zone | Features for the next-day model, all known before the auction closes |
| `anomalies` | timestamp_utc × bidding_zone | Hourly price anomalies (same-hour rolling baseline, z-score) |
| `weekday_weekend_prices` | year × bidding_zone | Weekday vs weekend prices, using `dim_date` |

**106 dbt tests** run on every pipeline run: unique keys, not-null checks, a price range
check (−600 to 5,000 €/MWh), non-negative MW values, allowed bidding zones and sources,
and relationship tests between facts and dimensions. Singular tests watch data quality
over time: they warn on any gap-filled hour and fail above a measured baseline, and
they warn if the anomaly rule flags more than 5% of hours. Because the pipeline uses
`dbt build`, a failing test stops the run before bad data reaches the forecasts.

## Engineering decisions

### Ingestion
- **UTC timestamps as keys.** Local time has a missing hour in spring and a repeated hour in autumn (daylight saving time). An earlier CSV version of this project had exactly these duplicates and gaps. Storing UTC removes the problem; local time is only derived for analysis.
- **15-minute to hourly.** Since 1 October 2025 the EU day-ahead market clears in 15-minute intervals. Ingestion averages them to hourly values (the same method as the official hourly index), so the full history has one consistent resolution. The same cleaning also handles Belgium's wind/solar data, which mixes hourly and 15-minute values.
- **One generic loader for all datasets.** Prices, load and wind/solar forecasts are entries in one config list (table, value column, fetch function, extra key columns). Adding a dataset means adding one entry, not a new script. Table names in SQL templates come only from this config, never from user input.
- **Idempotent loads.** Each chunk deletes its exact time range and re-inserts it in one transaction. Re-running the pipeline never creates duplicates, and a primary key enforces this in the database too.
- **Never delete on an empty response.** If the API returns no data for a period, existing rows are kept instead of being replaced with nothing.
- **Incremental with a high-watermark.** Each zone and dataset reloads from 7 days before its last loaded hour (picking up late corrections). A missed run or a longer break catches up automatically instead of leaving a gap. A full reload runs automatically on an empty database, or manually with `--full`.
- **Monthly chunks.** Large requests silently lost one hour per year at internal boundaries of the API client. Monthly chunks fixed it, verified by a NULL-count check before and after.
- **Retry with backoff.** The ENTSO-E API occasionally returns server errors (e.g. 599 when overloaded). Failed requests are retried with increasing waits, and only the error type is logged, so the API token never appears in logs.
- **Unit tests for the ingestion logic.** pytest covers resampling, time zones (including the autumn clock change), the table templates, retry and backoff, and that the API key never appears in the logs. The API and the database are replaced by fakes, so the tests run in under a second, and GitHub Actions runs them on every pull request. dbt tests check the data; pytest checks the code.

### Data quality
- **Validated data.** Loaded prices were cross-checked against independent sources (SMARD / Energy-Charts).
- **Source gaps are filled visibly, not hidden.** ENTSO-E has no SDAC prices for DE-LU and FR on 21 Nov 2026 (only a separate German auction published a price, which is deliberately not used). Raw keeps only real values; the intermediate and fact models fill missing hours with `is_imputed = true`. Prices use the same hour one week earlier; fundamentals look back up to three weeks, because some source gaps last several days in a row.
- **Thresholds based on measurement.** Imputation tests warn on any filled hour and fail only clearly above the measured baseline (fundamentals: 703 filled hours, about 0.5%, mostly Spain at 1.9%), so a broken load stops the pipeline but normal source gaps don't.
- **Documented source assumptions.** Germany uses the DE-LU zone, the same as the prices. Spain has no offshore wind (treated as 0); France reports offshore wind only from August 2023 (earlier hours treated as 0).
- **An anomaly rule that means something.** The first rule (20 €/MWh away from a 24-hour average) flagged about 50% of all hours, because that average contains the normal daily cycle. The current rule compares each hour with the same hour on the previous 28 days, in standard deviations, and flags about 2–3%. A test warns if the share ever exceeds 5%.
- **One calendar.** Weekday, weekend and year come from `dim_date`; national public holidays come from a versioned seed and are combined per zone in `int_calendar_by_zone`. Marts and models reuse it instead of redefining "non-working day". Regional holidays (e.g. German state holidays) are deliberately left out, because one bidding zone covers the whole country.

### Forecasting
- **One model definition for evaluation and forecasting.** All 30-day models live in `analytics/forecasting/models.py`, so the backtest evaluates exactly the code that produces the forecasts. Forecasts for all countries are written to one long-format table, `price_forecasts`.
- **Model choice is data-driven.** Each country is forecast with the model that had the lowest MAE in the latest backtest. The seasonal-naive baseline is part of every comparison, so a model is only used when it actually beats it.
- **No leakage in the next-day model.** Load and wind/solar forecasts are only published day-ahead, so they are used in a separate next-day model, never in the 30-day forecast. Every input is known before the auction closes: day-ahead forecasts (never actual values) and price lags from past auctions, joined on exact timestamps. Train/test split by date, never random.
- **Predict changes, not levels.** The first next-day model was worse than "same price as yesterday": the price per GW of residual load rose by about 50% in 2026, and a tree model trained on 2023–2025 levels can't follow such a shift. Predicting the change from yesterday's price fixed it.
- **MAE instead of MAPE.** Electricity prices can be close to zero or negative, which makes percentage errors meaningless. MAE is the main metric everywhere; the 30-day backtest also reports RMSE, which penalises large errors more.

### Environments and cloud
- **One codebase, two environments.** `ENV_FILE` selects the local or the Azure database; dbt uses separate targets for both. Secrets stay in untracked `.env` files and GitHub secrets.
- **Minimal firewall exposure.** The Azure server only accepts known IPs. The daily GitHub Actions run adds a rule for its own runner and removes it at the end, even if the run fails.
- **Reproducible environment.** Python version, all packages and the Prefect server image are pinned. Containerising the project exposed several hidden local assumptions (an unpinned driver change, a manually loaded seed, tables assumed to exist), which are now fixed.
- **Least-privilege cloud access.** The CI login is a service principal that can only manage the project's own resource group, not the whole Azure subscription.
- **Pinned transitive dependency.** Prefect starts a temporary server inside CI runs, which broke with a newer FastAPI version that was never pinned directly. `fastapi` is now pinned to a version verified to work with the pinned Prefect version.

## Key findings

**Day-ahead fundamentals improve next-day price forecasts in 47 of 48 months.**
Next-day hourly model per zone (gradient boosting, predicting the change from yesterday's
price), tested in a rolling backtest: for each month of 2026, the model is trained on all
earlier data and evaluated on that month only. Average MAE over the 12 months, €/MWh:

| Model | Belgium | Germany & Lux. | Spain | France |
|---|---|---|---|---|
| Naive: same hour yesterday | 34.2 | 37.6 | 22.5 | 31.8 |
| Gradient boosting, prices only | 29.8 | 32.8 | 20.1 | 29.1 |
| Gradient boosting + load/wind/solar forecasts | **24.9** | **22.4** | **15.4** | **23.7** |
| Months where fundamentals help | 12/12 | 12/12 | 11/12 | 12/12 |

The model is 25–40% more accurate than the naive baseline. Germany benefits most and most
consistently (17–47% per month), matching its high share of wind and solar. In Belgium and
France the gain is largest in winter, when wind drives the price, and smallest in summer,
when the solar pattern repeats daily and is already visible in past prices.

The only month without a gain is Spain, February 2026 (−2.7%), where a quarter of the days
had gap-filled wind data. Finding it showed that the quality flag also has to cover the
lagged inputs: hours whose inputs depend on filled values are now excluded from training
and testing, which reduced the loss from −7.4% to −2.7%.

Adding national public holidays as calendar features improved the prices-only model slightly
(−0.2 to −0.3 €/MWh) but barely changed the model with fundamentals: the day-ahead load
forecast already reflects holidays.

**2026 prices shifted up at the same residual load.** In Germany, the average price per
GW of residual load was 2.6–3.1 €/MWh in 2023–2025 and 4.6 in 2026 (about +50%), while
the residual load itself barely changed. The driver (fuel prices) is not in the data.
A first next-day model trained on price levels failed because of this; predicting
day-over-day changes solved it.

**Weekend prices are 24–28% lower** (2025 averages, €/MWh, from `weekday_weekend_prices`):

| Country | Weekday | Weekend | Discount |
|---|---|---|---|
| Germany & Luxembourg | 96.21 | 72.03 | 25.1% |
| Belgium | 88.58 | 67.49 | 23.8% |
| Spain | 70.97 | 51.02 | 28.1% |
| France | 66.06 | 48.56 | 26.5% |
| `public_holidays` | date × bidding_zone | dbt seed: national public holidays 2023–2027, generated with the `holidays` package |
| `int_calendar_by_zone` | date × bidding_zone | Weekend flag + public holidays → `is_non_working_day`, used by the marts and the next-day model |

Spain has the largest discount: lower weekend demand meets an unchanged solar surplus.

**The duck curve is clearly visible.** Average prices dip at midday (solar) and peak in
the evening. Spain has the deepest midday dip (about 40 €/MWh); Germany the highest
evening peak (about 145 €/MWh).

**Negative prices are frequent.** The four zones had 6,411 hours with negative prices
(Jan 2023 – Dec 2026). The strongest anomaly in Germany is 2 July 2023, 14:00, when the
price hit the market floor of −500 €/MWh on a sunny Sunday with low demand.

**November 2026 price spike.** In the 30 days up to 17 November 2026, the German daily
average price was 214.50 €/MWh (standard deviation 80, range 13 to 351), more than double
the 2025 average, driven by high gas prices and low wind.

**30-day model backtest** (train until 18 Oct 2026, test 19 Oct – 17 Nov 2026, MAE in
€/MWh, lower is better):

| Model | France | Germany | Spain |
|---|---|---|---|
| ARIMA | 66.35 | 82.28 | 56.68 |
| Holt-Winters | **63.47** | **62.49** | 84.18 |
| Prophet | 80.25 | 79.49 | 65.47 |
| Seasonal naive (baseline) | 67.92 | 72.41 | **49.48** |

Holt-Winters beat the baseline for France and Germany; for Spain, no model beat it.
Models trained only on past prices could not anticipate the regime shift of the test
month, whose prices were driven by gas prices and weather.

## Power BI dashboard

A three-page report on top of the Azure PostgreSQL warehouse
(`powerbi/energy_dashboard.pbix`).

**Data model:** the same star schema as in dbt: two fact tables
(`fct_dayahead_prices`, `fct_fundamentals_hourly`), the model evaluation results,
and shared dimensions for country and date. Single-direction relationships from the
dimensions to the facts, so one country or date filter applies to every table.

![Power BI data model](docs/images/powerbi_model.png)

**1. Prices:** KPIs (average, min/max, negative-price hours, data freshness),
monthly prices per country and the average daily profile. The profile shows the
"duck curve": cheap at midday because of solar, expensive in the evening.

![Prices page](docs/images/powerbi_prices.png)

**2. Fundamentals vs price:** daily residual load against price, coloured by year,
plus solar and wind by hour and by month. At the same residual load, 2026 prices sit
clearly higher than in 2024–2025: a level shift driven by fuel prices that are not in
the data. This is why the next-day model predicts changes instead of levels.

![Fundamentals page](docs/images/powerbi_fundamentals.png)

**3. Next-day model:** MAE per model and country, and the improvement from adding
day-ahead load/wind/solar forecasts (about 14–32%, largest in Germany).

![Next-day model page](docs/images/powerbi_next_day.png)

**Design choices**
- **Import mode** instead of DirectQuery: the data volume is small, visuals stay fast,
  and the report keeps working when the database is offline.
- **Measures** (DAX) for every KPI, so all visuals share one definition.
- Calculated in the warehouse where possible; Power BI only aggregates.

## Limitations and next steps

- **The 30-day backtest uses a single 30-day window.** Shifting it by one day changed the
  best model for France; it should get the same monthly rolling backtest as the next-day model.
- **No fuel prices.** Gas and CO₂ prices drive most of the 2026 level shift but are not
  in the data. Adding them should improve both the 30-day and the next-day models.
- **Each zone is modelled on its own.** European day-ahead markets are coupled: prices
  depend on neighbours' wind, solar and interconnector capacity. Using neighbouring zones'
  fundamentals as inputs is a natural next step.
- **The next-day model is evaluated, not deployed.** A live forecast for the auction
  would need a run timed around ENTSO-E's publication deadlines and handling for
  forecasts that are not yet published.
- **Gap filling is a rough substitute for weather.** Filling wind/solar gaps with the same
  hour 1–3 weeks earlier keeps the grid complete, but says little about the actual weather;
  hours that depend on filled values are therefore excluded from model training and testing.
- **The daily STL anomaly detection** uses one standard deviation over the whole history.
  A robust measure (MAD) or a rolling window would adapt better to changing volatility,
  as the hourly rule already does.
- The wide pivot lists the four zones explicitly; with many zones, the columns should be
  generated (e.g. `dbt_utils.pivot`).
- The Azure deployment runs on free trial credit, so the daily cloud run is switched off
  outside demo periods; the Docker setup runs the full pipeline locally at any time.

## Repository Structure
```

analytics/
  ingestion/      ENTSO-E fetch (prices, load, wind/solar) + generic idempotent loader
  forecasting/    30-day models (models.py, forecast_prices.py) + next-day model (next_day_model.py) and rolling backtest
  seasonality/    STL decomposition
  anomalies/      daily anomaly detection on STL residuals
  volatility/     volatility statistics
  evaluation/     backtest of the 30-day models vs. baseline
  prefect/        pipeline flow
  db.py           database connection (local or Azure via ENV_FILE)
dbt/
  models/         sources/ staging/ dims/ facts/ intermediate/ marts/
  tests/          singular data-quality tests (imputation, anomaly rate)
seeds/            bidding zone reference data
docker/           dbt profile for Docker / Azure
powerbi/          Power BI report (energy_dashboard.pbix)
docs/images/      screenshots
scripts/          one-off generators (public holidays seed)
.github/workflows/ daily pipeline run against Azure
Dockerfile, docker-compose.yml

```