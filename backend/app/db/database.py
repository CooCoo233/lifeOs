import logging
from collections.abc import Iterator
from pathlib import Path
from sqlite3 import Connection

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, URL
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import ConnectionPoolEntry

from app.core.config import DATABASE_URL
from app.db.migrations import MigrationError, migrate, require_current_schema


class _DatabaseLogFilter(logging.Filter):
    def __init__(self, *, pool: bool = False) -> None:
        super().__init__()
        self.pool = pool

    def filter(self, record: logging.LogRecord) -> bool:
        # Engine 的 DEBUG 包含结果行；Pool 的 INFO/DEBUG 可能格式化驱动异常。
        if record.levelno < (logging.WARNING if self.pool else logging.INFO):
            return False
        if self.pool or record.exc_info or record.exc_text:
            error_type = type(record.exc_info[1]).__name__ if record.exc_info else "unknown"
            record.msg = "数据库连接池故障（%s）" if self.pool else "数据库引擎故障（%s）"
            record.args = (error_type,)
            record.exc_info = record.exc_text = record.stack_info = None
        return True


_engine_log_filter = _DatabaseLogFilter()
_pool_log_filter = _DatabaseLogFilter(pool=True)


def create_db_engine(database_url: str | URL) -> Engine:
    """创建隐藏参数、启用外键的 SQLite 引擎。"""
    sqlite_engine = create_engine(
        database_url, connect_args={"check_same_thread": False}, hide_parameters=True,
        echo=False, echo_pool=False, logging_name="lifeos", pool_logging_name="lifeos",
    )
    sqlite_engine.logger.addFilter(_engine_log_filter)
    sqlite_engine.pool.logger.addFilter(_pool_log_filter)

    @event.listens_for(sqlite_engine, "connect")
    def enable_integrity_pragmas(connection: Connection, _: ConnectionPoolEntry) -> None:
        connection.execute("PRAGMA foreign_keys = ON").close()
        # SQLite REPLACE must run DELETE protection triggers on the old row.
        connection.execute("PRAGMA recursive_triggers = ON").close()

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
