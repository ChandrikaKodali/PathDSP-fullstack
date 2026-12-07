from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import get_settings

settings = get_settings()

database_url = settings.DATABASE_URL
if database_url.startswith("sqlite:///"):
    sqlite_file = database_url.replace("sqlite:///", "", 1)
    if sqlite_file != ":memory:":
        p = Path(sqlite_file)
        if not p.is_absolute():
            p = (Path(__file__).resolve().parent.parent.parent / p).resolve()
            database_url = f"sqlite:///{p.as_posix()}"
        p.parent.mkdir(parents=True, exist_ok=True)

connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}

engine = create_engine(
    database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    from app.models import db_models  # noqa: F401
    Base.metadata.create_all(bind=engine)
