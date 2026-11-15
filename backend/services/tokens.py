from datetime import UTC, datetime, timedelta

from jose import JWTError, jwt

from backend.config import checked_jwt_secret, get_settings
from backend.schemas.common import MAX_ID


def create_access_token(user_id: int) -> str:
    settings = get_settings()
    expires = datetime.now(UTC) + timedelta(minutes=settings.jwt_expire_minutes)
    secret = checked_jwt_secret(settings.jwt_secret)
    return jwt.encode({"sub": str(user_id), "exp": expires}, secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> int | None:
    settings = get_settings()
    try:
        user_id = int(jwt.decode(token, checked_jwt_secret(settings.jwt_secret), algorithms=[settings.jwt_algorithm])["sub"])
    except (JWTError, KeyError, ValueError, TypeError):
        return None
    return user_id if 1 <= user_id <= MAX_ID else None
