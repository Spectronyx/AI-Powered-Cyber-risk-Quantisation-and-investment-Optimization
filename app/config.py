"""Configuration settings for RiskOpt using pydantic-settings."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings with environment variable overrides."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    project_name: str = "Continuous Cyber Risk Quantification & Budget Optimisation"
    version: str = "0.1.0"
    seed: int = 42
    n_trials: int = 10000
    db_url: str = "sqlite:///riskopt.db"
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-3-5-sonnet-20241022"
    api_key: str | None = None  # Optional header auth X-API-Key
    requant_interval_min: int = 5
    host: str = "0.0.0.0"
    port: int = 8000
    base_dir: Path = Path(__file__).resolve().parent.parent
    data_dir: Path = Path(__file__).resolve().parent.parent / "data"


settings = Settings()
