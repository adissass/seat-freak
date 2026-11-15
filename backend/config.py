import os
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
MOVIEGLU_FIELDS = ("api_key", "client", "authorization", "territory", "geolocation")
MIN_JWT_SECRET_LENGTH = 32
PLACEHOLDER_JWT_SECRETS = {"change-me", "changeme", "change_me", "secret", "jwt-secret", "your-secret-key", "supersecret"}
JWT_SECRET_HELP = (
    "JWT_SECRET must be a random value of at least 32 characters, not a placeholder. "
    "Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(48))\" and put it in your .env file."
)


class InsecureSecretError(RuntimeError):
    pass


def checked_jwt_secret(secret: str) -> str:
    if secret.strip().lower() in PLACEHOLDER_JWT_SECRETS or len(secret.strip()) < MIN_JWT_SECRET_LENGTH:
        raise InsecureSecretError(JWT_SECRET_HELP)
    return secret


def env_files() -> tuple[Path, ...] | None:
    """SEATFREAK_ENV_FILE overrides which .env file is read; set it empty (as the tests do) to read none."""
    override = os.environ.get("SEATFREAK_ENV_FILE")
    if override is None:
        return (ROOT / ".env", ROOT / "backend" / ".env")
    return (Path(override),) if override else None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=env_files(),
        extra="ignore",
        populate_by_name=True,
    )

    database_url: str = "postgresql+psycopg://seatfreak:seatfreak@localhost:5433/seatfreak"
    test_database_url: str = "postgresql+psycopg://seatfreak:seatfreak@localhost:5433/seatfreak_test"

    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24

    ticketmaster_api_key: str = ""
    seatgeek_client_id: str = ""
    seatgeek_client_secret: str = ""
    tmdb_token: str = Field("", validation_alias=AliasChoices("TMDB_TOKEN", "TMDB_READ_ACCESS_TOKEN"))
    movieglu_api_key: str = ""
    movieglu_client: str = ""
    movieglu_authorization: str = ""
    movieglu_territory: str = "XX"
    movieglu_api_version: str = "v201"
    movieglu_geolocation: str = "-22.0;14.0"

    movieglu_mode: Literal["", "sandbox", "eval"] = ""
    movieglu_sandbox_api_key: str = ""
    movieglu_sandbox_client: str = ""
    movieglu_sandbox_authorization: str = ""
    movieglu_sandbox_territory: str = ""
    movieglu_sandbox_geolocation: str = ""
    movieglu_eval_api_key: str = ""
    movieglu_eval_client: str = ""
    movieglu_eval_authorization: str = ""
    movieglu_eval_territory: str = ""
    movieglu_eval_geolocation: str = ""

    default_city: str = "Blacksburg"
    default_state: str = "VA"
    default_latitude: float = 37.2296
    default_longitude: float = -80.4139
    default_radius_miles: int = 50
    local_timezone: str = "America/New_York"
    sync_days_ahead: int = 30
    showtime_days_ahead: int = 1

    event_ttl_hours: int = 6
    showtime_ttl_hours: int = 6
    now_playing_ttl_hours: int = 24
    movie_ttl_days: int = 7

    @model_validator(mode="after")
    def _apply_movieglu_profile(self) -> Self:
        """MOVIEGLU_MODE=sandbox|eval selects the MOVIEGLU_SANDBOX_* or MOVIEGLU_EVAL_* credentials."""
        if self.movieglu_mode:
            for name in MOVIEGLU_FIELDS:
                value = getattr(self, f"movieglu_{self.movieglu_mode}_{name}")
                if value:
                    setattr(self, f"movieglu_{name}", value)
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
