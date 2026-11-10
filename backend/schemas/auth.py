from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field

from backend.schemas.common import ORM, CleanStr


def _bcrypt_length(value: str) -> str:
    if len(value.encode()) > 72:
        raise ValueError("must be at most 72 bytes")
    return value


Password = Annotated[CleanStr, Field(min_length=8), AfterValidator(_bcrypt_length)]


class RegisterIn(BaseModel):
    email: EmailStr
    password: Password
    display_name: Annotated[CleanStr, Field(min_length=1, max_length=100)]
    home_city: Annotated[CleanStr | None, Field(max_length=100)] = None


class LoginIn(BaseModel):
    email: EmailStr
    password: CleanStr


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(ORM):
    id: int
    email: str
    display_name: str
    home_city: str | None
    is_admin: bool
    created_at: datetime
