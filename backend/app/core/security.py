from datetime import UTC, datetime, timedelta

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


def create_access_token(user_id: int) -> str:
    """为已验证的用户签发有过期时间的访问令牌。"""
    expires_at = datetime.now(UTC) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode({"sub": str(user_id), "exp": expires_at}, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> int:
    """校验访问令牌并返回其用户 ID。"""
    claims = jwt.decode(
        token, SECRET_KEY, algorithms=[ALGORITHM], options={"require": ["sub", "exp"]},
    )
    subject = claims["sub"]
    if not isinstance(subject, str) or len(subject) > 19 or not subject.isdecimal():
        raise jwt.InvalidTokenError("Invalid user ID")

    user_id = int(subject)
    if not 0 < user_id <= 2**63 - 1:
        raise jwt.InvalidTokenError("Invalid user ID")
    return user_id
