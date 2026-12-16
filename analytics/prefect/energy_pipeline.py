from prefect import flow, task
import subprocess
import os
from dotenv import load_dotenv

# Load local or cloud settings; every step (Python scripts and dbt) inherits them
load_dotenv(os.getenv("ENV_FILE", ".env"))

#--------------- TASKS ----------- #

@task
def ingest_data():
    subprocess.run(["python", "-m", "analytics.ingestion.ingest_data"], check=True)

@task
def run_dbt():
    # build = seeds + models + tests, in dependency order
    subprocess.run(["dbt", "build"], check=True)

@task
def forecast_prices():
    subprocess.run(["python", "-m", "analytics.forecasting.forecast_prices"], check=True)

@task
def next_day_model():
    # Next-day hourly model with day-ahead fundamentals; reads ml_next_day_features (dbt)
    subprocess.run(["python", "-m", "analytics.forecasting.next_day_model"], check=True)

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


#----MASTER FLOW---#
@flow(name="energy_pipeline")
def energy_pipeline():
    ingest_data()
    run_dbt()
    evaluation()
    forecast_prices()
    next_day_model()
    seasonality()
    anomalies()
    volatility()
    
    

#-----ENTRY POINT------#
if __name__ == "__main__":
    energy_pipeline()