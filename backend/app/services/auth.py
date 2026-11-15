from secrets import token_urlsafe
from sqlite3 import SQLITE_CONSTRAINT_UNIQUE

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, UserResponse

_dummy_password_hash = hash_password(token_urlsafe(32))


class PasswordsDoNotMatchError(Exception):
    """注册密码和确认密码不一致。"""


class UsernameTakenError(Exception):
    """用户名已被注册。"""


class InvalidCredentialsError(Exception):
    """登录凭据无效。"""


def register_user(db: Session, credentials: RegisterRequest) -> UserResponse:
    """确认密码一致后，创建用户并保存密码哈希。"""
    if credentials.password != credentials.confirm_password:
        raise PasswordsDoNotMatchError

    user = User(
        username=credentials.username,
        nickname=credentials.nickname,
        password_hash=hash_password(credentials.password),
    )
    db.add(user)
    try:
        db.flush()
        result = UserResponse.from_user(user)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # 由数据库唯一索引处理并发注册，其他完整性错误继续抛出。
        if getattr(exc.orig, "sqlite_errorcode", None) != SQLITE_CONSTRAINT_UNIQUE:
            raise
        raise UsernameTakenError from exc

    return result


def authenticate_user(db: Session, credentials: LoginRequest) -> User:
    """验证凭据，返回当前事务中的用户。"""
    user = db.scalar(select(User).where(User.username == credentials.username))
    # 两种凭据错误都执行哈希校验，减少通过耗时判断账号是否存在的线索。
    password_hash = user.password_hash if user is not None else _dummy_password_hash
    if not verify_password(credentials.password, password_hash) or user is None:
        raise InvalidCredentialsError

    return user
