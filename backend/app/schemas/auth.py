from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints

from app.models.user import User

Username = Annotated[str, Field(min_length=1, max_length=50)]
Nickname = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
Password = Annotated[str, Field(min_length=1, max_length=1024)]


class LoginRequest(BaseModel):
    username: Username
    password: Password
    # False keeps the CLI contract: revocable Bearer session, no cookie, Origin optional (ADR 0002/0004).
    cookie_session: bool = False
    remember_me: bool = False


class SessionRequest(BaseModel):
    session_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")] | None = None


class UserResponse(BaseModel):
    id: int
    username: str
    nickname: str

    @classmethod
    def from_user(cls, user: User) -> Self:
        return cls(id=user.id, username=user.username, nickname=user.display_name)


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserResponse


class RegisterRequest(BaseModel):
    username: Username
    nickname: Nickname
    password: Password
    confirm_password: Password
