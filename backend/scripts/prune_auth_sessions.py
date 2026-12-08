"""显式删除绝对过期已满 7 天的认证会话；未到绝对期限的会话一律保留。"""

import argparse
import logging
import os
import time
from collections.abc import Sequence
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.database import create_db_engine
from app.db.migrations import MigrationError, require_current_schema
from app.services.auth_session_prune import MAX_PRUNE_BATCH, prune_expired_sessions

logger = logging.getLogger(__name__)


def _batch_size(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("批次必须是 1 至 500 的整数") from None
    if not 1 <= parsed <= MAX_PRUNE_BATCH:
        raise argparse.ArgumentTypeError("批次必须是 1 至 500 的整数")
    return parsed


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path, help="要清理的现有 SQLite 文件")
    parser.add_argument("--batch-size", type=_batch_size, default=MAX_PRUNE_BATCH, metavar="1..500")
    args = parser.parse_args(argv)

    try:
        path = args.database.resolve(strict=True)
        if not path.is_file():
            raise OSError("数据库必须是已存在的文件")
        url = URL.create("sqlite", database=path.as_uri(), query={"mode": "rw", "uri": "true"})
        engine = create_db_engine(url)
        try:
            require_current_schema(engine)
            with Session(engine) as db:
                sessions, uses = prune_expired_sessions(db, int(time.time()), args.batch_size)
        finally:
            engine.dispose()
    except (OSError, SQLAlchemyError, MigrationError, ValueError) as exc:
        logger.error("认证会话清理失败（%s）", type(exc).__name__)
        return 1
    logger.info("已删除 %s 个过期认证会话，并清除 %s 条轮换记录。", sessions, uses)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
