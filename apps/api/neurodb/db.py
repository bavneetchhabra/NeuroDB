import os

from sqlalchemy import URL, create_engine


def database(role):
    url = URL.create("postgresql+psycopg", username=f"neuro_{role}",
                     password=os.environ[f"{role.upper()}_PASSWORD"],
                     host=os.getenv("DB_HOST", "db"), database="neurodb")
    return create_engine(url, pool_pre_ping=True, hide_parameters=True, connect_args={"connect_timeout": 3})
