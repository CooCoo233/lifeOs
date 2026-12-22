"""Check, back up, or restore an explicitly selected SQLite file offline."""

import argparse
import sqlite3
from collections.abc import Sequence
from functools import partial
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.db.migrations import CURRENT_VERSION
from app.db.safety import (
    DEV_ISOLATION_MARKER, ISOLATION_MARKER, SafetyError, backup_database, verify_database,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "backup", "restore"))
    parser.add_argument("--database", type=Path, required=True, help="源文件；restore 时为已归档的备份")
    parser.add_argument("--output", type=Path, help="备份或恢复的新文件；必须不存在")
    parser.add_argument("--version", type=int, default=CURRENT_VERSION, help="预期的源库和输出版本")
    parser.add_argument("--marker", choices=("isolated", "dev-isolated", "unmarked"), default="isolated",
                        help="默认要求测试隔离标记；dev_isolated 隔离开发库用 dev-isolated；"
                             "已授权的未标记库必须显式指定 unmarked")
    args = parser.parse_args(argv)
    if (args.action == "check") != (args.output is None):
        parser.error("check 不接受 --output，backup 和 restore 必须提供 --output。")

    marker = {"isolated": ISOLATION_MARKER, "dev-isolated": DEV_ISOLATION_MARKER, "unmarked": 0}[args.marker]
    verify = partial(verify_database, version=args.version, marker=marker)
    try:
        if args.action == "check":
            verify(args.database)
        else:
            if args.action == "restore":
                verify(args.database)
            backup_database(args.database, args.output, verify=verify)
    except SafetyError as error:
        print(f"{error.code}: {error}")
    except FileExistsError:
        print("destination_exists: 输出文件已存在，未覆盖。")
    except (sqlite3.Error, SQLAlchemyError) as error:
        print(f"unreadable_database: SQLite 无法读取或检查数据库（{type(error).__name__}）。")
    except OSError as error:
        print(f"file_error: 无法处理指定文件（{type(error).__name__}）。")
    else:
        print(f"ok: {args.action}; version={args.version}; marker=0x{marker:08X}; "
              "integrity_check=ok; foreign_key_violations=0")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
