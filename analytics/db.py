import os
import sqlalchemy as sa
from dotenv import load_dotenv


load_dotenv(os.getenv("ENV_FILE", ".env"))


def get_engine():
    """Return a SQLAlchemy engine for Postgres database, using the settings from the environment"""
    user = os.getenv("POSTGRES_USER")
    password = os.getenv("POSTGRES_PASSWORD")
    db = os.getenv("POSTGRES_DB")
    host = os.getenv("POSTGRES_HOST")
    port = os.getenv("POSTGRES_PORT")
    sslmode = os.getenv("POSTGRES_SSLMODE", "prefer")
    url = sa.URL.create(
        "postgresql",
        username=user,
        password=password,
        host=host,
        port=int(port),
        database=db,
    )
    return sa.create_engine(
        url, connect_args={"sslmode": sslmode}
    )