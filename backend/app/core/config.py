import os
from pathlib import Path
from dotenv import load_dotenv

# 加载 .env 文件（如果存在）
# 优先级：系统环境变量 > .env 文件
load_dotenv()

# 项目根目录（backend）
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# JWT配置
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))

# API 基础地址（不包含具体路由）
TEST_API_BASE_URL = os.getenv("LIFEOS_API_TARGET") or "http://127.0.0.1:8000"
PRODUCTION_API_BASE_URL = os.getenv("LIFEOS_PRODUCTION_API_TARGET") or None

# 数据库配置
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'lifeos.db'}")

# SQLite数据库文件路径（用于目录检查）
SQLITE_DB_PATH = BASE_DIR / "lifeos.db"
