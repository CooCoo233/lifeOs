from pwdlib import PasswordHash

_password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """生成密码哈希，不保存明文密码。"""
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """校验明文密码是否匹配已有密码哈希。"""
    return _password_hash.verify(password, password_hash)
