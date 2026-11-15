from collections.abc import Iterator
from pathlib import Path
from sqlite3 import Connection

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import ConnectionPoolEntry

from app.core.config import DATABASE_URL
from app.db.migrations import MigrationError, migrate, require_current_schema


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
    """为显式初始化的调用方保留入口；应用启动不会调用。"""
    migrate(engine)


def check_db() -> None:
    """在启动时检查数据库，避免误建空文件或自动修改旧库。"""
    database = engine.url.database
    if database not in (None, "", ":memory:") and not engine.url.query.get("uri"):
        if not Path(database).is_file():
            raise MigrationError("数据库文件不存在。请先运行 python -m scripts.migrate 初始化。")
    require_current_schema(engine)
