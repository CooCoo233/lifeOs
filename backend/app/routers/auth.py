from collections.abc import Awaitable, Callable
from secrets import token_urlsafe
from sqlite3 import SQLITE_CONSTRAINT_UNIQUE
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.db.database import get_db
from app.dependencies import get_current_user
from app.models import User


class AuthRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        route_handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await route_handler(request)
            except RequestValidationError:
                # 只返回路由声明的错误说明，避免回显请求里的密码。
                code = status.HTTP_422_UNPROCESSABLE_CONTENT
                detail = self.responses.get(code, {}).get("description", "请求参数无效")
                return JSONResponse(
                    status_code=code,
                    content={"detail": detail},
                )

        return handle


router = APIRouter(prefix="/api/auth", tags=["auth"], route_class=AuthRoute)
_dummy_password_hash = hash_password(token_urlsafe(32))
Username = Annotated[str, Field(min_length=1, max_length=50)]
Password = Annotated[str, Field(min_length=1)]


class LoginRequest(BaseModel):
    username: Username
    password: Password


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class RegisterRequest(BaseModel):
    username: Username
    password: Password
    confirm_password: Password


class UserResponse(BaseModel):
    id: int
    username: str


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    responses={
        409: {"description": "用户名已存在"},
        422: {"description": "注册参数无效"},
    },
)
def register(
    credentials: RegisterRequest,
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    """确认密码一致后，创建用户并保存密码哈希。"""
    if credentials.password != credentials.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="两次输入的密码不一致",
        )

    user = User(
        username=credentials.username,
        password_hash=hash_password(credentials.password),
    )
    db.add(user)
    try:
        db.flush()
        result = UserResponse(id=user.id, username=user.username)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # 由数据库唯一索引处理并发注册，其他完整性错误继续抛出。
        if getattr(exc.orig, "sqlite_errorcode", None) != SQLITE_CONSTRAINT_UNIQUE:
            raise
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="用户名已存在",
        ) from exc

    return result


@router.post(
    "/login",
    responses={
        401: {"description": "用户名或密码错误"},
        422: {"description": "登录参数无效"},
    },
)
def login(
    credentials: LoginRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> LoginResponse:
    """验证用户名和密码并签发访问令牌。"""
    user = db.scalar(select(User).where(User.username == credentials.username))
    # 两种凭据错误都执行哈希校验，减少通过耗时判断账号是否存在的线索。
    password_hash = user.password_hash if user is not None else _dummy_password_hash
    if not verify_password(credentials.password, password_hash) or user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )

    response.headers["Cache-Control"] = "no-store"
    return LoginResponse(access_token=create_access_token(user.id))


@router.get("/me", responses={401: {"description": "登录凭据无效或已过期"}})
def me(
    response: Response,
    user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    """返回当前登录用户的公开信息。"""
    response.headers["Cache-Control"] = "no-store"
    return UserResponse(id=user.id, username=user.username)
