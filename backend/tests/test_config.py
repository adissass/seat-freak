import pytest
from pydantic import ValidationError

from backend.config import Settings, get_settings


def test_defaults_point_at_local_docker_database_and_blacksburg():
    settings = Settings(_env_file=None)
    assert settings.database_url.endswith("@localhost:5433/seatfreak")
    assert (settings.default_city, settings.default_state, settings.default_radius_miles) == ("Blacksburg", "VA", 50)
    assert (settings.event_ttl_hours, settings.movie_ttl_days) == (6, 7)
    assert settings.movieglu_territory == "XX"


def test_environment_overrides_defaults(monkeypatch):
    monkeypatch.setenv("TICKETMASTER_API_KEY", "abc")
    monkeypatch.setenv("EVENT_TTL_HOURS", "2")
    settings = Settings(_env_file=None)
    assert settings.ticketmaster_api_key == "abc" and settings.event_ttl_hours == 2


def test_settings_are_cached():
    assert get_settings() is get_settings()


def test_tmdb_read_access_token_is_accepted(monkeypatch):
    monkeypatch.setenv("TMDB_READ_ACCESS_TOKEN", "read-token")
    assert Settings(_env_file=None).tmdb_token == "read-token"
    monkeypatch.setenv("TMDB_TOKEN", "plain-token")
    assert Settings(_env_file=None).tmdb_token == "plain-token"


def sandbox_and_eval(monkeypatch, mode: str | None):
    for profile in ("SANDBOX", "EVAL"):
        for name, value in [("API_KEY", "key"), ("CLIENT", "client"), ("AUTHORIZATION", "Basic abc"),
                            ("TERRITORY", "XX" if profile == "SANDBOX" else "US"),
                            ("GEOLOCATION", "-22.0;14.0" if profile == "SANDBOX" else "37.2;-80.4")]:
            monkeypatch.setenv(f"MOVIEGLU_{profile}_{name}", f"{profile.lower()}-{value}" if name in ("API_KEY", "CLIENT") else value)
    if mode is not None:
        monkeypatch.setenv("MOVIEGLU_MODE", mode)


@pytest.mark.parametrize(("mode", "key", "territory"), [("sandbox", "sandbox-key", "XX"), ("eval", "eval-key", "US")])
def test_movieglu_mode_selects_a_credential_profile(monkeypatch, mode, key, territory):
    sandbox_and_eval(monkeypatch, mode)
    settings = Settings(_env_file=None)
    assert (settings.movieglu_api_key, settings.movieglu_territory, settings.movieglu_authorization) == (key, territory, "Basic abc")


def test_movieglu_without_mode_uses_plain_variables(monkeypatch):
    sandbox_and_eval(monkeypatch, None)
    monkeypatch.setenv("MOVIEGLU_API_KEY", "plain")
    settings = Settings(_env_file=None)
    assert (settings.movieglu_api_key, settings.movieglu_territory) == ("plain", "XX")


def test_empty_profile_values_do_not_override(monkeypatch):
    monkeypatch.setenv("MOVIEGLU_MODE", "sandbox")
    monkeypatch.setenv("MOVIEGLU_TERRITORY", "XX")
    assert Settings(_env_file=None).movieglu_territory == "XX"


def test_unknown_movieglu_mode_is_rejected(monkeypatch):
    monkeypatch.setenv("MOVIEGLU_MODE", "production")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


@pytest.mark.parametrize(("value", "expected"), [(None, 2), ("", None), ("/tmp/custom.env", 1)])
def test_env_file_override(monkeypatch, value, expected):
    from backend.config import env_files

    if value is None:
        monkeypatch.delenv("SEATFREAK_ENV_FILE", raising=False)
    else:
        monkeypatch.setenv("SEATFREAK_ENV_FILE", value)
    files = env_files()
    assert (len(files) if files else None) == expected


def test_tests_never_read_real_env_files():
    settings = get_settings()
    assert not (settings.ticketmaster_api_key or settings.tmdb_token or settings.movieglu_api_key or settings.seatgeek_client_id)
