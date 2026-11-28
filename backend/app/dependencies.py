from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.database import get_db
from app.models import User
from app.services.auth_sessions import InvalidSessionError, activity_due, check_session

_bearer = HTTPBearer(bearerFormat="JWT", auto_error=False)
# Release the request transaction before response middleware records session activity on a separate connection.
Database = Annotated[Session, Depends(get_db, scope="function")]


def no_store(response: Response) -> None:
    """禁止缓存包含令牌或用户私有数据的响应。"""
    response.headers["Cache-Control"] = "no-store"


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="登录凭据无效或已过期",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Database,
) -> User:
    """从有效的 Bearer 令牌中获取当前用户。"""
    if credentials is None:
        raise _unauthorized()

    try:
        user_id, session_id = decode_access_token(credentials.credentials)
        if session_id is not None:
            session = check_session(db, session_id, user_id)
            if (request.headers.get("X-LifeOS-Activity") == "1" and not request.url.path.startswith("/api/auth/")
                    and request.method != "OPTIONS" and activity_due(session)):
                request.state.auth_activity = (db.get_bind(), session.id, user_id)
    except (InvalidTokenError, InvalidSessionError):
        raise _unauthorized() from None

    user = db.get(User, user_id)
    if user is None:
        raise _unauthorized()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
