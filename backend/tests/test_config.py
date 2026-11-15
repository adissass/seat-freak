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
