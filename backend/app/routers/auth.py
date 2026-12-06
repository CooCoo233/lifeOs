import logging

from fastapi import APIRouter, HTTPException, Request, Response, status
from jwt import InvalidTokenError
from sqlalchemy.exc import SQLAlchemyError

from app.core.auth_admission import AUTH_LIMIT_RESPONSES
from app.core.config import AUTH_COOKIE_NAME, AUTH_COOKIE_PATH, AUTH_COOKIE_SECURE, AUTH_TRUSTED_ORIGINS
from app.core.security import decode_access_token
from app.dependencies import CurrentUser, Database
from app.routers.common import VALIDATION_ERROR_STATUS, validation_error_doc
from app.schemas.auth import LoginRequest, LoginResponse, RegisterRequest, SessionRequest, UserResponse
from app.services.auth import (
    InvalidCredentialsError,
    PasswordsDoNotMatchError,
    UsernameTakenError,
    authenticate_user,
    register_user,
)
from app.services.auth_sessions import (
    InvalidSessionError, SessionConflictError, SessionGrant, open_session, recognizable_bearer_session,
    refresh_session, revoke_session,
)

router = APIRouter(prefix="/auth", tags=["auth"])
_logger = logging.getLogger(__name__)
_COOKIE_ATTRIBUTES = {"path": AUTH_COOKIE_PATH, "httponly": True, "secure": AUTH_COOKIE_SECURE, "samesite": "lax"}


def _check_origin(request: Request, *, required: bool = True) -> None:
    origins = request.headers.getlist("origin")
    if not origins and not required:
        return
    if len(origins) != 1 or origins[0] not in AUTH_TRUSTED_ORIGINS:
        raise HTTPException(status_code=403, detail="请求来源不受信任")


def _send_grant(response: Response, grant: SessionGrant) -> LoginResponse:
    response.set_cookie(AUTH_COOKIE_NAME, grant.refresh_token, max_age=grant.max_age, **_COOKIE_ATTRIBUTES)
    return grant.response


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    responses={
        **AUTH_LIMIT_RESPONSES,
        409: {"description": "用户名已存在"},
        VALIDATION_ERROR_STATUS: validation_error_doc("注册参数无效"),
    },
)
def register(credentials: RegisterRequest, db: Database) -> UserResponse:
    """注册一个新账号。"""
    try:
        return register_user(db, credentials)
    except PasswordsDoNotMatchError as exc:
        raise HTTPException(
            status_code=VALIDATION_ERROR_STATUS,
            detail="两次输入的密码不一致",
        ) from exc
    except UsernameTakenError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="用户名已存在",
        ) from exc


@router.post(
    "/login",
    responses={
        **AUTH_LIMIT_RESPONSES,
        401: {"description": "用户名或密码错误"},
        VALIDATION_ERROR_STATUS: validation_error_doc("登录参数无效"),
    },
)
def login(credentials: LoginRequest, request: Request, response: Response, db: Database) -> LoginResponse:
    """验证用户名和密码，按客户端能力签发会话。"""
    _check_origin(request, required=credentials.cookie_session)
    try:
        user = authenticate_user(db, credentials)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    if credentials.cookie_session:
        return _send_grant(response, open_session(
            db, user, credentials.remember_me, request.cookies.get(AUTH_COOKIE_NAME),
        ))
    # 现行 CLI 合同（ADR 0002/0004）：无 Cookie 仍创建可撤销会话，不签发浏览器 Cookie，缺 Origin 也可登录。
    return open_session(db, user, credentials.remember_me, None).response


@router.post("/refresh", responses={401: {"description": "会话不可用"}, 403: {"description": "来源不可信"},
                                    409: {"description": "非直接前代重放或会话已切换"}})
def refresh(request: Request, response: Response, db: Database, payload: SessionRequest | None = None) -> LoginResponse:
    _check_origin(request)
    token = request.cookies.get(AUTH_COOKIE_NAME)
    try:
        return _send_grant(response, refresh_session(
            db, token, payload.session_id if payload else None,
        ))
    except InvalidSessionError:
        headers = {"X-LifeOS-Session": "missing"} if not token else None
        raise HTTPException(status_code=401, detail="登录凭据无效或已过期", headers=headers) from None
    except SessionConflictError:
        raise HTTPException(status_code=409, detail="登录会话已变更，请重试") from None


def _logout_bearer(request: Request) -> tuple[int, str] | None:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() == "bearer" and token:
        try:
            return decode_access_token(token)
        except InvalidTokenError:
            return None
    return None


def _logout_must_check_origin(request: Request, db: Database) -> bool:
    """带 Refresh Cookie，或 Origin 已经出现时，退出必须校验来源。

    只有完全没有 Refresh Cookie，且 Bearer 是可验证、带 sid、仍能识别到服务端会话的 JWT，
    才允许省略 Origin。无效 Bearer、无 sid、对不上会话都不能跳过。识别只读，不撤销。
    """
    if AUTH_COOKIE_NAME in request.cookies or request.headers.getlist("origin"):
        return True
    bearer = _logout_bearer(request)
    if bearer is None:
        return True
    try:
        return recognizable_bearer_session(db, bearer) is None
    finally:
        db.rollback()


@router.post("/logout", status_code=204, responses={
    401: {"description": "缺少可验证的退出凭据或无法识别目标会话"},
    403: {"description": "来源不可信"},
    409: {"description": "会话标识冲突或保留其他会话的 Cookie"},
    503: {"description": "无法确认服务端撤销"},
})
def logout(request: Request, response: Response, db: Database, payload: SessionRequest | None = None) -> Response:
    if _logout_must_check_origin(request, db):
        _check_origin(request)
    cookie = request.cookies.get(AUTH_COOKIE_NAME)
    try:
        result = revoke_session(db, cookie, payload.session_id if payload else None, _logout_bearer(request))
    except InvalidSessionError:
        detail = ("退出凭据无效或无法识别目标会话" if cookie or request.headers.get("Authorization")
                  else "缺少可验证的退出凭据")
        raise HTTPException(status_code=401, detail=detail) from None
    except SessionConflictError:
        raise HTTPException(status_code=409, detail="退出凭据与预期会话不匹配") from None
    except SQLAlchemyError:
        _logger.warning("无法确认服务端会话撤销")
        raise HTTPException(status_code=503, detail="无法确认服务端会话撤销") from None
    outcome = "already-revoked" if result.already_revoked else "revoked"
    if result.preserve_cookie:
        raise HTTPException(status_code=409, detail="目标会话已撤销，保留当前浏览器的其他会话",
                            headers={"X-LifeOS-Logout": outcome})
    response.delete_cookie(AUTH_COOKIE_NAME, **_COOKIE_ATTRIBUTES)
    response.headers["X-LifeOS-Logout"] = outcome
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get(
    "/me",
    responses={401: {"description": "登录凭据无效或已过期"}},
)
def me(user: CurrentUser) -> UserResponse:
    """返回当前登录用户的公开信息。"""
    return UserResponse.from_user(user)
