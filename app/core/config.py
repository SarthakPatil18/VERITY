"""Environment-based settings. Secrets stay in the environment, not in code."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.constants import (
    ABSOLUTE_MAX_DATASET_BYTES,
    ABSOLUTE_MAX_DATASET_ROWS,
    ABSOLUTE_MAX_REQUERY_ROUNDS,
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="VERITY_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "local"
    log_level: str = "INFO"
    database_url: str = "sqlite:///./artifacts/verity.db"
    artifact_dir: Path = Path("./artifacts")
    data_dir: Path = Path("./data")
    auto_create_tables: bool = True
    host: str = "127.0.0.1"
    port: int = 8741

    max_requery_rounds: int = ABSOLUTE_MAX_REQUERY_ROUNDS
    finalize_confidence: float = 0.85
    review_confidence: float = 0.55
    temporal_window_seconds: int = 300
    max_evidence_per_action: int = 50
    oracle_max_evidence: int = 200
    max_dataset_bytes: int = ABSOLUTE_MAX_DATASET_BYTES
    max_dataset_rows: int = ABSOLUTE_MAX_DATASET_ROWS
    max_request_bytes: int = 2_000_000
    train_fraction: float = 0.70
    validation_fraction: float = 0.15
    random_seed: int = 42

    cors_origins: str = ""
    llm_provider: str = "template"
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_model: str = ""
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 1

    log_dir: Path = Field(default=Path("./logs"))

    @field_validator("max_requery_rounds")
    @classmethod
    def cap_requery_rounds(cls, value: int) -> int:
        if value < 0 or value > ABSOLUTE_MAX_REQUERY_ROUNDS:
            raise ValueError(
                f"VERITY_MAX_REQUERY_ROUNDS must be between 0 and {ABSOLUTE_MAX_REQUERY_ROUNDS}."
            )
        return value

    @field_validator("max_dataset_bytes")
    @classmethod
    def cap_dataset_bytes(cls, value: int) -> int:
        if value < 1 or value > ABSOLUTE_MAX_DATASET_BYTES:
            raise ValueError(
                f"VERITY_MAX_DATASET_BYTES must be between 1 and {ABSOLUTE_MAX_DATASET_BYTES}."
            )
        return value

    @field_validator("max_dataset_rows")
    @classmethod
    def cap_dataset_rows(cls, value: int) -> int:
        if value < 1 or value > ABSOLUTE_MAX_DATASET_ROWS:
            raise ValueError(
                f"VERITY_MAX_DATASET_ROWS must be between 1 and {ABSOLUTE_MAX_DATASET_ROWS}."
            )
        return value

    @field_validator("max_request_bytes")
    @classmethod
    def cap_request_bytes(cls, value: int) -> int:
        if value < 1 or value > 50_000_000:
            raise ValueError("VERITY_MAX_REQUEST_BYTES must be between 1 and 50000000.")
        return value

    @field_validator("llm_max_retries")
    @classmethod
    def cap_explanation_retries(cls, value: int) -> int:
        if value < 0 or value > 2:
            raise ValueError("VERITY_LLM_MAX_RETRIES must be between 0 and 2.")
        return value

    @field_validator("llm_timeout_seconds")
    @classmethod
    def positive_llm_timeout(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("VERITY_LLM_TIMEOUT_SECONDS must be positive.")
        return value

    @field_validator("finalize_confidence", "review_confidence")
    @classmethod
    def probability_range(cls, value: float) -> float:
        if not 0.0 < value < 1.0:
            raise ValueError("Confidence thresholds must be between 0 and 1, exclusive.")
        return value

    def model_post_init(self, __context: object) -> None:
        if not self.review_confidence < self.finalize_confidence:
            raise ValueError("review_confidence must be lower than finalize_confidence.")
        fractions = self.train_fraction + self.validation_fraction
        if fractions >= 1 or self.train_fraction <= 0 or self.validation_fraction <= 0:
            raise ValueError(
                "Train and validation fractions must be positive and sum to less than 1."
            )

    @property
    def test_fraction(self) -> float:
        return 1.0 - self.train_fraction - self.validation_fraction

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    def public_dict(self) -> dict[str, object]:
        """Settings that are safe to log. The API key is never included."""
        return {
            "environment": self.environment,
            "database": "sqlite" if self.database_url.startswith("sqlite") else "external",
            "llm_provider": self.llm_provider,
            "max_requery_rounds": self.max_requery_rounds,
            "finalize_confidence": self.finalize_confidence,
            "review_confidence": self.review_confidence,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
