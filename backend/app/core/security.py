from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe

import jwt
from pwdlib import PasswordHash

from app.core.config import ACCESS_TOKEN_EXPIRE_MINUTES, ALGORITHM, SECRET_KEY

_password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """生成密码哈希，不保存明文密码。"""
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """校验明文密码是否匹配已有密码哈希。"""
    return _password_hash.verify(password, password_hash)


def create_access_token(user_id: int, *, session_id: str, expires_by: int | None = None) -> str:
    """为已验证的用户签发绑定服务端会话的访问令牌。"""
    if (not isinstance(session_id, str) or len(session_id) != 32
            or any(char not in "0123456789abcdef" for char in session_id)):
        raise ValueError("Access JWT requires a session id")
    expires_at = datetime.now(UTC) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    expiry = int(expires_at.timestamp())
    if expires_by is not None:
        expiry = min(expiry, expires_by)
    claims = {"sub": str(user_id), "exp": expiry, "sid": session_id, "jti": token_urlsafe(16)}
    return jwt.encode(claims, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> tuple[int, str]:
    """校验访问令牌并返回用户 ID 与会话 ID。"""
    claims = jwt.decode(
        token, SECRET_KEY, algorithms=[ALGORITHM], options={"require": ["sub", "exp", "sid"]},
    )
    subject = claims["sub"]
    if not isinstance(subject, str) or len(subject) > 19 or not subject.isdecimal():
        raise jwt.InvalidTokenError("Invalid user ID")

    user_id = int(subject)
    if not 0 < user_id <= 2**63 - 1:
        raise jwt.InvalidTokenError("Invalid user ID")
    session_id = claims["sid"]
    if not isinstance(session_id, str) or len(session_id) != 32:
        raise jwt.InvalidTokenError("Invalid session ID")
    return user_id, session_id
