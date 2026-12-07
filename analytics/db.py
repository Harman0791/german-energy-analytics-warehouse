import os
import sqlalchemy as sa
from dotenv import load_dotenv


load_dotenv()


def get_engine():
    """Return a SQLAlchemy engine for Postgres database, using the settings from the environment"""
    user = os.getenv("POSTGRES_USER")
    password = os.getenv("POSTGRES_PASSWORD")
    db = os.getenv("POSTGRES_DB")
    host = os.getenv("POSTGRES_HOST")
    port = os.getenv("POSTGRES_PORT")
    return sa.create_engine(f"postgresql://{user}:{password}@{host}:{port}/{db}")