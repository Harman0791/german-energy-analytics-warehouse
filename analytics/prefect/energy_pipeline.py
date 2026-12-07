from prefect import flow, task
import subprocess

#--------------- TASKS ----------- #

@task
def ingest_data():
    subprocess.run(["python", "-m", "analytics.ingestion.ingest_data"], check=True)

@task
def run_dbt():
    # build = seeds + models + tests, in dependency order
    subprocess.run(["dbt", "build"], check=True)

@task
def forecast_germany():
    subprocess.run(["python","-m","analytics.forecasting.german_prophet_forecast"],check=True)

@task
def forecast_france():
    subprocess.run(["python","-m","analytics.forecasting.france_arima_forecast"],check=True)

@task
def forecast_spain():
    subprocess.run(["python","-m","analytics.forecasting.spain_holt_winter_forecasts"],check=True)

@task
def seasonality():
    subprocess.run(["python", "-m","analytics.seasonality.seasonality_all_countries"], check=True)

@task
def anomalies():
    subprocess.run(["python", "-m","analytics.anomalies.detect_anomalies"], check=True)

@task
def volatility():
    subprocess.run(["python", "-m","analytics.volatility.calc_volatility"], check=True)

@task
def evaluation():
    subprocess.run(["python", "-m","analytics.evaluation.evaluate_models"], check=True)

@task
def load_to_postgres():
    subprocess.run(["python","-m", "analytics.forecasting.load_forecasts_to_db"], check=True)

#----MASTER FLOW---#
@flow(name="energy_pipeline")
def energy_pipeline():
    ingest_data()
    run_dbt()
    forecast_germany()
    forecast_france()
    forecast_spain()
    load_to_postgres()
    seasonality()
    anomalies()
    volatility()
    evaluation()
    

#-----ENTRY POINT------#
if __name__ == "__main__":
    energy_pipeline()