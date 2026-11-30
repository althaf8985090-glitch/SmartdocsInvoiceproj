"""Process configuration loaded from the environment.

Secrets stay in the environment. This module does not log the MongoDB URI.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ALLOWED_ENVIRONMENTS = frozenset({"development", "test", "demo", "production"})


def _env_files() -> tuple[str, ...]:
    """Return .env files that exist, without failing when none are present.

    A local run can use a .env file in the working directory or at the
    repository root. The process also accepts variables from the environment.
    """
    config_path = Path(__file__).resolve()
    candidates = (
        Path.cwd() / ".env",
        config_path.parents[3] / ".env",
        config_path.parents[2] / ".env",
    )
    seen: list[str] = []
    for candidate in candidates:
        if candidate.is_file():
            text = str(candidate)
            if text not in seen:
                seen.append(text)
    return tuple(seen)


class Settings(BaseSettings):
    """Runtime settings for the API and the worker.

    Attributes:
        app_env: development, test, demo, or production.
        mongodb_uri: MongoDB connection URI. It is not logged.
        mongodb_database: Database name inside that server.
        cors_origins: Comma-separated browser origins allowed to call the API.
        storage_path: Private directory for original invoice files.
        log_level: Standard library log level name.
        session_absolute_hours: Hard session lifetime from sign-in.
        session_idle_minutes: Idle session lifetime.
        login_failure_limit: Failed attempts that lock one email and source.
        login_lockout_minutes: How long that lock lasts.
        ai_provider: `gemini` or `mock`. Mock is refused outside test and demo.
        ai_external_processing_authorized: Required before Gemini can send invoice text.
        gemini_model: Model id sent to the Gemini API.
        gemini_timeout_seconds: How long one Gemini call may take.
        gemini_api_key: Server-side key. It is not logged.
        job_lock_minutes: Age after which a running job is failed.
        job_attempt_limit: Stored on the job. A person can still ask for another attempt.
        staff_delete_pin: Pin required before an administrator can delete a staff
            account. It is not logged. Empty means deletion is unavailable.
    """

    model_config = SettingsConfigDict(
        env_file=_env_files() or None,
        extra="ignore",
    )

    app_env: str = "development"
    mongodb_uri: str = Field(alias="MONGODB_URI")
    mongodb_database: str = Field(default="smartdocs", alias="MONGODB_DATABASE")
    cors_origins: str = "http://localhost:5173"
    storage_path: Path = Path("/data/documents")
    log_level: str = "INFO"
    session_absolute_hours: int = Field(default=12, ge=1)
    session_idle_minutes: int = Field(default=60, ge=1)
    login_failure_limit: int = Field(default=5, ge=1)
    login_lockout_minutes: int = Field(default=15, ge=1)
    ai_provider: str = Field(default="gemini", alias="AI_PROVIDER")
    ai_external_processing_authorized: bool = Field(
        default=False, alias="AI_EXTERNAL_PROCESSING_AUTHORIZED"
    )
    gemini_timeout_seconds: int = Field(default=30, ge=1, alias="GEMINI_TIMEOUT_SECONDS")
    gemini_model: str = Field(default="", alias="GEMINI_MODEL")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    job_lock_minutes: int = Field(default=15, ge=1, alias="JOB_LOCK_MINUTES")
    job_attempt_limit: int = Field(default=3, ge=1, alias="JOB_ATTEMPT_LIMIT")
    staff_delete_pin: str = Field(default="", alias="STAFF_DELETE_PIN")

    @field_validator("app_env")
    @classmethod
    def check_environment(cls, value: str) -> str:
        """Reject unknown environment names before the process serves traffic."""
        if value not in _ALLOWED_ENVIRONMENTS:
            allowed = ", ".join(sorted(_ALLOWED_ENVIRONMENTS))
            raise ValueError(f"APP_ENV must be one of: {allowed}")
        return value

    @field_validator("mongodb_uri")
    @classmethod
    def check_mongodb_scheme(cls, value: str) -> str:
        """Accept only a MongoDB URI."""
        if not value.startswith(("mongodb://", "mongodb+srv://")):
            raise ValueError("MONGODB_URI must start with mongodb:// or mongodb+srv://")
        return value

    @model_validator(mode="after")
    def check_provider(self) -> Settings:
        """Keep Gemini and the mock provider inside their documented gates.

        The mock provider cannot start in production, where its output could
        be mistaken for a real extraction. There is no second model.
        """
        if self.ai_provider not in {"gemini", "mock"}:
            raise ValueError("AI_PROVIDER must be gemini or mock")
        if self.ai_provider == "mock" and self.app_env not in {"test", "demo"}:
            raise ValueError("AI_PROVIDER=mock is only allowed when APP_ENV is test or demo")
        if self.ai_provider == "gemini" and not self.ai_external_processing_authorized:
            raise ValueError("Gemini requires AI_EXTERNAL_PROCESSING_AUTHORIZED=true")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        """Return configured browser origins, ignoring blank entries."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def storage_path_is_synced(self) -> bool:
        """Return whether document storage sits inside a OneDrive directory."""
        return "onedrive" in str(self.storage_path).casefold()


@lru_cache
def get_settings() -> Settings:
    """Return the process settings, loaded once.

    Tests that change environment variables must clear this cache first.
    """
    return Settings()
