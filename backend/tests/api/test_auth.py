from datetime import UTC, datetime, timedelta

import pytest
from jose import jwt

from backend.config import InsecureSecretError, Settings, checked_jwt_secret, get_settings
from backend.main import create_app
from backend.schemas.common import MAX_ID
from backend.services.passwords import hash_password, verify_password
from backend.services.tokens import create_access_token, decode_access_token
from backend.tests.api.conftest import auth


def token(claims: dict, secret: str | None = None) -> dict[str, str]:
    settings = get_settings()
    return {"Authorization": f"Bearer {jwt.encode(claims, secret or settings.jwt_secret, algorithm=settings.jwt_algorithm)}"}


def register(client, **overrides):
    body = {"email": "new@example.com", "password": "s3cret-pass", "display_name": "New"} | overrides
    return client.post("/api/auth/register", json=body)


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_register_login_and_me(client):
    created = register(client, email="New.User@Example.com", home_city="Blacksburg")
    assert created.status_code == 201 and created.json()["email"] == "new.user@example.com"
    assert "password_hash" not in created.json()
    login = client.post("/api/auth/login", json={"email": "NEW.user@example.com", "password": "s3cret-pass"})
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"})
    assert me.json()["display_name"] == "New" and me.json()["home_city"] == "Blacksburg"


def test_duplicate_email_conflicts_case_insensitively(client, user):
    assert register(client, email="FAN@example.com").status_code == 409


@pytest.mark.parametrize(("overrides", "status"), [
    ({"password": "short"}, 422),
    ({"password": "a" * 72}, 201),
    ({"password": "a" * 73}, 422),
    ({"password": "é" * 36}, 201),
    ({"password": "é" * 37}, 422),
    ({"password": "pass\x00word1"}, 422),
    ({"display_name": ""}, 422),
    ({"display_name": "d" * 100}, 201),
    ({"display_name": "d" * 101}, 422),
    ({"display_name": "Zoë 東京 🎸"}, 201),
    ({"display_name": "bad\x00name"}, 422),
    ({"home_city": "c" * 101}, 422),
    ({"email": "not-an-email"}, 422),
    ({"email": ""}, 422),
])
def test_register_validation(client, overrides, status):
    assert register(client, **overrides).status_code == status


@pytest.mark.parametrize("password", ["wrong-pass", "", "x" * 500, "é" * 100])
def test_wrong_passwords_are_401_never_500(client, user, password):
    assert client.post("/api/auth/login", json={"email": user.email, "password": password}).status_code == 401


def test_unknown_email_is_401(client):
    assert client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "password123"}).status_code == 401


@pytest.mark.parametrize("headers", [
    {},
    {"Authorization": "Bearer nope"},
    {"Authorization": "Basic abc"},
    token({"sub": "abc"}),
    token({"sub": str(MAX_ID + 1)}),
    token({"sub": "0"}),
    token({"nosub": "1"}),
    token({"sub": "1", "exp": datetime.now(UTC) - timedelta(minutes=1)}),
    token({"sub": "1"}, secret="someone-elses-secret"),
    token({"sub": "1"}, secret="change-me"),
])
def test_bad_tokens_are_401(client, user, headers):
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_token_for_deleted_user_is_401(client, db, user):
    headers = auth(user)
    db.delete(user)
    db.flush()
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_token_round_trip_and_password_helpers():
    assert decode_access_token(create_access_token(42)) == 42
    hashed = hash_password("correct horse")
    assert verify_password("correct horse", hashed) and not verify_password("wrong", hashed)
    assert not verify_password("x" * 73, hashed)


def test_token_signed_with_the_old_default_secret_is_rejected(client, user):
    forged = jwt.encode({"sub": str(user.id)}, "change-me", algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_jwt_secret_has_no_default():
    assert Settings.model_fields["jwt_secret"].default == ""


@pytest.mark.parametrize("secret", ["", "   ", "change-me", "CHANGE-ME", "secret", "short-but-not-placeholder", "x" * 31])
def test_missing_short_or_placeholder_secrets_are_refused(secret):
    with pytest.raises(InsecureSecretError, match="JWT_SECRET"):
        checked_jwt_secret(secret)


@pytest.fixture
def jwt_secret(monkeypatch):
    def use(secret: str) -> None:
        monkeypatch.setenv("JWT_SECRET", secret)
        get_settings.cache_clear()

    yield use
    monkeypatch.undo()
    get_settings.cache_clear()


@pytest.mark.parametrize("secret", ["", "change-me", "too-short"])
def test_api_refuses_to_start_with_an_insecure_secret(jwt_secret, secret):
    jwt_secret(secret)
    with pytest.raises(InsecureSecretError, match="secrets.token_urlsafe"):
        create_app()


def test_tokens_are_refused_when_the_secret_is_insecure(jwt_secret):
    jwt_secret("change-me")
    with pytest.raises(InsecureSecretError):
        create_access_token(1)
    with pytest.raises(InsecureSecretError):
        decode_access_token("anything")


def test_a_random_secret_starts_the_api_and_round_trips_tokens(jwt_secret):
    jwt_secret("k" * 32)
    assert create_app().title == "Seat Freak API"
    assert decode_access_token(create_access_token(7)) == 7
