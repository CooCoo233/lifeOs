"""显式清除 SQLite 过期创建响应，永久保留键标记直到账号删除。"""

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.database import create_db_engine
from app.db.migrations import MigrationError, require_current_schema
from app.services.create_idempotency import MAX_PRUNE_BATCH, prune_expired

logger = logging.getLogger(__name__)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path, help="要清理的现有 SQLite 文件")
    parser.add_argument("--batch-size", type=int, default=MAX_PRUNE_BATCH, choices=range(1, MAX_PRUNE_BATCH + 1),
                        metavar="1..500")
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
                count = prune_expired(db, args.batch_size)
        finally:
            engine.dispose()
    except (OSError, SQLAlchemyError, MigrationError) as exc:
        logger.error("幂等记录清理失败（%s）", type(exc).__name__)
        return 1
    logger.info("已清理 %s 条过期载荷，保留键标记。", count)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
