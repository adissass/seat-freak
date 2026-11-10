from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT / ".env", ROOT / "backend" / ".env"),
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://seatfreak:seatfreak@localhost:5433/seatfreak"
    test_database_url: str = "postgresql+psycopg://seatfreak:seatfreak@localhost:5433/seatfreak_test"

    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24

    ticketmaster_api_key: str = ""
    seatgeek_client_id: str = ""
    seatgeek_client_secret: str = ""
    tmdb_token: str = ""
    movieglu_api_key: str = ""
    movieglu_client: str = ""
    movieglu_authorization: str = ""
    movieglu_territory: str = "XX"
    movieglu_api_version: str = "v201"
    movieglu_geolocation: str = "-22.0;14.0"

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
