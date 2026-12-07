from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    APP_NAME: str = "PathDSP - Explainable Drug Sensitivity Prediction System"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = False

    SECRET_KEY: str = "change-this-to-a-secure-random-64-char-hex-secret-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    DATABASE_URL: str = f"sqlite:///{(PROJECT_ROOT / 'data' / 'pathdsp.db').as_posix()}"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    DATA_DIR: str = str(PROJECT_ROOT / "data")
    BACKEND_DATA_DIR: str = str(BACKEND_DIR / "data")
    MODELS_DIR: str = str(BACKEND_DIR / "models")
    REPORTS_DIR: str = str(PROJECT_ROOT / "reports")
    UPLOAD_MAX_SIZE_MB: int = 50

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def data_path(self) -> Path:
        p = Path(self.DATA_DIR)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        return p

    @property
    def raw_data_path(self) -> Path:
        return self.data_path / "raw"

    @property
    def processed_data_path(self) -> Path:
        return self.data_path / "processed"

    @property
    def pathways_data_path(self) -> Path:
        return self.data_path / "pathways"

    @property
    def backend_data_path(self) -> Path:
        p = Path(self.BACKEND_DATA_DIR)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        return p

    @property
    def models_data_path(self) -> Path:
        p = Path(self.MODELS_DIR)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        return p

    @property
    def reports_path(self) -> Path:
        p = Path(self.REPORTS_DIR)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        return p

    @property
    def smtp_configured(self) -> bool:
        return bool(self.SMTP_HOST and self.SMTP_FROM)


@lru_cache()
def get_settings() -> Settings:
    settings = Settings()
    for d in [
        settings.data_path,
        settings.backend_data_path,
        settings.raw_data_path,
        settings.processed_data_path,
        settings.pathways_data_path,
        settings.models_data_path,
        settings.reports_path,
    ]:
        d.mkdir(parents=True, exist_ok=True)
    return settings
