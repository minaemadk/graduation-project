import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

DB_HOST = os.getenv("DB_HOST", r"localhost\SQLEXPRESS")
DB_NAME = os.getenv("DB_NAME", "DocVerifyDb")
DB_USER = os.getenv("DB_USER", "docverify_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "StrongPassword123!")

connection_url = URL.create(
    "mssql+mssqlpython",
    username=DB_USER,
    password=DB_PASSWORD,
    host=DB_HOST,
    database=DB_NAME,
    query={
        "TrustServerCertificate": "yes",
    },
)

engine = create_engine(connection_url, pool_pre_ping=True)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


def test_connection():
    with engine.connect() as connection:
        return connection.execute(text("SELECT 1")).scalar_one()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()