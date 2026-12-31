"""Application settings. Must not import runtime-only libraries."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT_DIR / "config"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    llm_provider: Literal["groq"] = "groq"
    llm_model: str = "openai/gpt-oss-120b"
    llm_api_key: SecretStr = SecretStr("")
    llm_timeout_seconds: float = Field(10, gt=0)
    llm_max_completion_tokens: int = Field(700, gt=0)
    llm_reasoning_effort: Literal["low", "medium", "high"] = "low"
    llm_temperature: float = Field(0.5, ge=0, le=2)
    llm_classifier_enabled: bool = False

    llm_rpm: int = Field(10, gt=0)
    llm_rpd: int = Field(100, gt=0)
    llm_tpm: int = Field(8000, gt=0)
    llm_tpd: int = Field(200000, gt=0)

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    fastembed_cache_path: Path = Path(".cache/fastembed")
    embedding_threads: int = Field(1, gt=0)
    embedding_batch_size: int = Field(16, gt=0)
    processed_data_path: Path = Path("data/processed/schemes.json")
    snapshot_dir: Path = Path("data/snapshots")
    index_dir: Path = Path("data/index")
    top_k: int = Field(4, gt=0)
    min_similarity: float = Field(0.6, ge=-1, le=1)
    max_question_chars: int = Field(300, gt=0)

    rate_limit_per_minute: int = Field(6, gt=0)
    rate_limit_per_day: int = Field(50, gt=0)

    @field_validator(
        "fastembed_cache_path", "processed_data_path", "snapshot_dir", "index_dir"
    )
    @classmethod
    def _resolve_path(cls, value: Path) -> Path:
        return value if value.is_absolute() else ROOT_DIR / value


@lru_cache
def get_settings() -> Settings:
    return Settings()
