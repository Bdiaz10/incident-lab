import logging
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

load_dotenv()

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    logger.error("DATABASE_URL is not set")
    raise RuntimeError("DATABASE_URL is not set. Add it to your environment or .env file.")

engine = create_engine(DATABASE_URL)
logger.info("Database engine created: %s", engine.url.render_as_string(hide_password=True))

if os.getenv("SQL_ECHO") == "1":
    logging.getLogger("sqlalchemy.engine").setLevel(logging.INFO)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    logger.debug("DB session opened")
    try:
        yield db
    finally:
        db.close()
        logger.debug("DB session closed")