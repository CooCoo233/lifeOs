from collections.abc import Iterator
from sqlite3 import Connection

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import ConnectionPoolEntry

from app.core.config import DATABASE_URL, SQLITE_DB_PATH


def create_db_engine(database_url: str) -> Engine:
    """创建启用外键约束的 SQLite 引擎。"""
    sqlite_engine = create_engine(database_url, connect_args={"check_same_thread": False})

    @event.listens_for(sqlite_engine, "connect")
    def enable_foreign_keys(connection: Connection, _: ConnectionPoolEntry) -> None:
        connection.execute("PRAGMA foreign_keys = ON").close()

    return sqlite_engine


engine = create_db_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    """为当前请求提供数据库会话。"""
    with SessionLocal() as session:
        yield session


def init_db() -> None:
    """
    初始化数据库。
    调用 Base.metadata.create_all 创建所有表（如果尚未存在）。
    """
    # 确保SQLite数据库文件所在目录存在
    SQLITE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    # 创建所有表
    Base.metadata.create_all(bind=engine)
