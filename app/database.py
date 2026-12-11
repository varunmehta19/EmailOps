
"""Database engine, session factory, and declarative base."""

import os

from dotenv import load_dotenv
from sqlalchemy import MetaData, create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv()

REQUIRED_DATABASE_VARIABLES = (
    "DB_HOST",
    "DB_PORT",
    "DB_NAME",
    "DB_USER",
    "DB_PASSWORD",
)

for variable in REQUIRED_DATABASE_VARIABLES:
    if not os.getenv(variable):
        raise ValueError(
            f"Missing database configuration: {variable}"
        )

DATABASE_URL = URL.create(
    drivername="mysql+pymysql",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST"),
    port=int(os.environ["DB_PORT"]),
    database=os.getenv("DB_NAME"),
    query={"charset": "utf8mb4"},
)

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": (
        "fk_%(table_name)s_%(column_0_N_name)s"
        "_%(referred_table_name)s"
    ),
    "pk": "pk_%(table_name)s",
}

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=1800,
    echo=False,
    connect_args={
        "init_command": "SET SESSION time_zone = '+00:00'",
    },
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Declarative base for all EmailOps ORM models."""

    metadata = MetaData(
        naming_convention=NAMING_CONVENTION
    )
