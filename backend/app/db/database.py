from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from app.core.config import DATABASE_URL, SQLITE_DB_PATH

# 使用统一配置创建引擎
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    pass

def init_db():
    """
    初始化数据库。
    调用 Base.metadata.create_all 创建所有表（如果尚未存在）。
    """
    # 确保SQLite数据库文件所在目录存在
    SQLITE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    # 创建所有表
    Base.metadata.create_all(bind=engine)
