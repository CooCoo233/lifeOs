"""显式升级指定的 SQLite 文件；已存在的数据库必须先生成新备份。"""

import argparse
import logging
import sqlite3
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.engine import Connection, URL
from sqlalchemy.exc import SQLAlchemyError

from app.db.database import create_db_engine
from app.db import migrations
from app.db.migrations import MigrationError, migrate, require_current_schema
from app.db.safety import SafetyError, backup_database, verify_snapshot, verify_upgrade_backup

logger = logging.getLogger(__name__)


def _verify_target(connection: Connection, version: int) -> None:
    marker = connection.exec_driver_sql("PRAGMA application_id").scalar_one()
    verify_snapshot(connection.connection.driver_connection, version, marker)


def main(argv: Sequence[str] | None = None) -> int:
    """要求操作者显式指定目标文件；备份成功后才允许升级。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-version", action="version", version=str(migrations.CURRENT_VERSION),
                        help="仅输出当前源码迁移目标版本")
    parser.add_argument("--database", required=True, type=Path, help="要检查或升级的 SQLite 文件")
    parser.add_argument("--backup", type=Path, help="已存在的数据库升级前必填；必须是新文件")
    parser.add_argument("--check", action="store_true", help="只读检查是否已达到当前版本")
    args = parser.parse_args(argv)
    path = args.database.resolve()

    try:
        if args.check:
            if args.backup is not None:
                raise MigrationError("--check 不接受 --backup。")
            url = URL.create("sqlite", database=path.as_uri(), query={"mode": "ro", "uri": "true"})
        else:
            if path.exists():
                if not path.is_file() or args.backup is None:
                    raise MigrationError("升级已有数据库必须指定 SQLite 文件和新的 --backup 路径。")
                backup_database(path, args.backup.absolute(), verify=verify_upgrade_backup)
                logger.info("升级前备份已通过源版本校验。")
            elif args.backup is not None:
                raise MigrationError("目标数据库不存在；初始化空库时请省略 --backup。")
            url = URL.create("sqlite", database=str(path))

        engine = create_db_engine(url)
        try:
            if args.check:
                require_current_schema(engine)
                logger.info("数据库已达到当前版本。")
            else:
                logger.info("数据库已升级到版本 %s。", migrate(engine, verify=_verify_target))
        finally:
            engine.dispose()
    except (MigrationError, SafetyError) as error:
        logger.error("数据库操作失败：%s", error)
        return 1
    except (OSError, sqlite3.Error, SQLAlchemyError) as error:
        logger.error("数据库操作失败（%s）。", type(error).__name__)
        return 1
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
