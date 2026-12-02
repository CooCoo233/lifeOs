import os
import re
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import load_dotenv
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

# 加载 .env 文件（如果存在）
# 优先级：系统环境变量 > .env 文件
load_dotenv()

# 项目根目录（backend）
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# JWT配置
_DEVELOPMENT_SECRET = "dev-secret-key-change-in-production"
SECRET_KEY = os.getenv("SECRET_KEY", _DEVELOPMENT_SECRET)
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
if not 1 <= ACCESS_TOKEN_EXPIRE_MINUTES <= 30:
    raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES 必须在 1–30 之间。")

ENVIRONMENT = os.getenv("LIFEOS_ENV", "development")
if ENVIRONMENT not in {"development", "test", "production"}:
    raise ValueError("LIFEOS_ENV 必须为 development、test 或 production。")
AUTH_COOKIE_SECURE = ENVIRONMENT == "production"
if AUTH_COOKIE_SECURE and (
    len(SECRET_KEY.encode()) < 32 or any(char.isspace() for char in SECRET_KEY)
    or SECRET_KEY in {_DEVELOPMENT_SECRET, "your-secret-key-here-change-in-production"}
):
    raise ValueError("生产环境必须配置独立的 JWT 签名密钥。")

AUTH_COOKIE_NAME = "__Host-lifeos_refresh" if AUTH_COOKIE_SECURE else "lifeos_refresh_dev"
_dev_cookie_port = os.getenv("LIFEOS_DEV_COOKIE_PORT") if ENVIRONMENT == "development" else None
if _dev_cookie_port is not None:
    if not re.fullmatch(r"[1-9][0-9]{3,4}", _dev_cookie_port) or not 1024 <= int(_dev_cookie_port) <= 65535:
        raise ValueError("LIFEOS_DEV_COOKIE_PORT 必须是 1024–65535 的十进制端口号。")
    AUTH_COOKIE_NAME = f"lifeos_refresh_dev_{_dev_cookie_port}"
AUTH_COOKIE_PATH = "/" if AUTH_COOKIE_SECURE else "/api/auth"
_LOCAL_ORIGINS = ",".join(
    f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (5173, 4173)
)
AUTH_TRUSTED_ORIGINS = frozenset(
    origin.strip() for origin in os.getenv("AUTH_TRUSTED_ORIGINS", "" if AUTH_COOKIE_SECURE else _LOCAL_ORIGINS)
    .split(",") if origin.strip()
)
if not AUTH_TRUSTED_ORIGINS:
    raise ValueError("必须配置 AUTH_TRUSTED_ORIGINS。")
for _origin in AUTH_TRUSTED_ORIGINS:
    try:
        _url = urlsplit(_origin)
        _port = _url.port
    except ValueError:
        raise ValueError("AUTH_TRUSTED_ORIGINS 包含无效来源。") from None
    if (
        _url.scheme not in {"http", "https"} or not _url.hostname
        or _origin != f"{_url.scheme}://{_url.netloc}" or _url.username is not None or "*" in _origin
        or any(char.isspace() for char in _origin) or _url.netloc.endswith(":") or _port == 0
        or (AUTH_COOKIE_SECURE and _url.scheme != "https")
        or (not AUTH_COOKIE_SECURE and _url.hostname not in {"localhost", "127.0.0.1", "::1"})
    ):
        raise ValueError("AUTH_TRUSTED_ORIGINS 只接受完整来源，生产必须为 HTTPS，开发仅允许回环地址。")

# 数据库配置
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'lifeos.db'}")

if ENVIRONMENT == "production":
    try:
        _database_url = make_url(DATABASE_URL)
    except ArgumentError:
        raise ValueError("生产 DATABASE_URL 必须指向明确的 SQLite 文件。") from None
    if (
        not os.getenv("DATABASE_URL")
        or _database_url.drivername not in {"sqlite", "sqlite+pysqlite"}
        or not _database_url.database or not Path(_database_url.database).is_absolute()
        or _database_url.query
    ):
        raise ValueError("生产 DATABASE_URL 必须指向明确的 SQLite 绝对文件路径。")

# SQLite数据库文件路径（用于目录检查）
SQLITE_DB_PATH = BASE_DIR / "lifeos.db"
