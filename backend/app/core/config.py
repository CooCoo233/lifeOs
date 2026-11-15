import os
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import load_dotenv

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

_ENVIRONMENT = os.getenv("LIFEOS_ENV", "development")
if _ENVIRONMENT not in {"development", "test", "production"}:
    raise ValueError("LIFEOS_ENV 必须为 development、test 或 production。")
AUTH_COOKIE_SECURE = _ENVIRONMENT == "production"
if AUTH_COOKIE_SECURE and (
    len(SECRET_KEY.encode()) < 32 or SECRET_KEY in {_DEVELOPMENT_SECRET, "your-secret-key-here-change-in-production"}
):
    raise ValueError("生产环境必须配置独立的 JWT 签名密钥。")

AUTH_COOKIE_NAME = "__Host-lifeos_refresh" if AUTH_COOKIE_SECURE else "lifeos_refresh_dev"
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
    _url = urlsplit(_origin)
    if (
        _url.scheme not in {"http", "https"} or not _url.hostname
        or _origin != f"{_url.scheme}://{_url.netloc}" or _url.username is not None or "*" in _origin
        or (AUTH_COOKIE_SECURE and _url.scheme != "https")
        or (not AUTH_COOKIE_SECURE and _url.hostname not in {"localhost", "127.0.0.1", "::1"})
    ):
        raise ValueError("AUTH_TRUSTED_ORIGINS 只接受完整来源，生产必须为 HTTPS，开发仅允许回环地址。")

# 数据库配置
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'lifeos.db'}")

# SQLite数据库文件路径（用于目录检查）
SQLITE_DB_PATH = BASE_DIR / "lifeos.db"
