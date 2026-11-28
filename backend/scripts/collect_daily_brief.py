"""采集或检查指定 SQLite 文件中的北京时间当日简报。"""

import argparse
import json
import logging
from collections.abc import Sequence
from datetime import UTC
from pathlib import Path
from time import monotonic
from typing import cast
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.business_time import BUSINESS_TIME_ZONE, business_day, utc_now
from app.db.database import create_db_engine
from app.db.migrations import MigrationError, require_current_schema
from app.services.daily_brief import DailyBriefService, Trigger
from app.services.daily_brief_sources import (
    BriefProviders, JsonKnowledgePool, configured_brief_providers, get_brief_providers,
)

_logger = logging.getLogger(__name__)
_BACKEND = Path(__file__).resolve().parents[1]
_NOT_PUBLISHED = {"unavailable", "attempt_expired", "date_changed", "attempt_superseded"}


class RunnerConfigurationError(Exception):
    """Carry only an internal diagnostic category."""


def _database_path(path: Path) -> Path:
    try:
        resolved = path.resolve(strict=True)
        if not resolved.is_file():
            raise OSError
    except (OSError, ValueError, RuntimeError):
        raise RunnerConfigurationError("database_path") from None
    return resolved


def _providers(ranking: str) -> BriefProviders:
    providers = configured_brief_providers(local_only=ranking == "local", base_dir=_BACKEND)
    if not isinstance(providers.knowledge, JsonKnowledgePool):
        raise RunnerConfigurationError("knowledge_not_configured")
    try:
        with providers.knowledge.path.open("rb") as source:
            if not source.read(1):
                raise OSError
    except (OSError, ValueError):
        raise RunnerConfigurationError("knowledge_unreadable") from None
    return providers


def _legacy(args: argparse.Namespace) -> int:
    try:
        path = _database_path(args.database)
        engine = create_db_engine(URL.create("sqlite", database=path.as_uri(), query={"mode": "rw", "uri": "true"}))
        try:
            require_current_schema(engine)
            with Session(engine) as db:
                result = DailyBriefService(get_brief_providers()).collect(db, cast(Trigger, args.trigger))
        finally:
            engine.dispose()
    except RunnerConfigurationError:
        _logger.error("每日简报命令失败（%s）", "OSError")
        return 1
    except (OSError, SQLAlchemyError, MigrationError, ValidationError) as error:
        _logger.error("每日简报命令失败（%s）", type(error).__name__)
        return 1
    _logger.info("每日简报 date=%s status=%s reason=%s", result.brief_date, result.status, result.unavailable_reason)
    return 2 if result.status == "unavailable" else 0


def _run(args: argparse.Namespace) -> int:
    started = utc_now().astimezone(UTC)
    start_tick = monotonic()
    action = "status" if args.status else "check" if args.check else "collect"
    ranking = args.ranking or "local"
    event = {
        "schema_version": 1,
        "event_id": str(uuid4()),
        "brief_date": business_day(started).isoformat(),
        "timezone": BUSINESS_TIME_ZONE,
        "action": action,
        "trigger_source": args.trigger if action == "collect" else None,
        "started_at": started.isoformat(),
        "outcome": None,
        "sorting_mode": "none",
        "published_item_count": 0,
        "failure_category": None,
    }
    code = 0
    try:
        path = _database_path(args.database)
        engine = create_db_engine(URL.create("sqlite", database=path.as_uri(), query={
            "mode": "rw" if action == "collect" else "ro", "uri": "true",
        }))
        try:
            require_current_schema(engine)
            if action == "check":
                providers = _providers(ranking)
                event.update(outcome="check_ok", ranking_policy=ranking, ranker_enabled=providers.ranker is not None)
            elif action == "status":
                with Session(engine) as db:
                    data = DailyBriefService(BriefProviders(), clock=utc_now).read(db)
                event.update(outcome="status", brief_date=data.brief_date.isoformat(), status=data.status,
                             unavailable_reason=data.unavailable_reason, item_count=len(data.items),
                             manual_retry_available=data.manual_retry_available)
            else:
                with Session(engine) as db:
                    result = DailyBriefService(_providers(ranking), clock=utc_now).execute(db, cast(Trigger, args.trigger))
                event.update(brief_date=result.day.isoformat(), outcome=result.outcome, sorting_mode=result.sorting_mode,
                             published_item_count=result.published_item_count, failure_category=result.failure_category)
                code = 4 if result.outcome in _NOT_PUBLISHED else 0
        finally:
            engine.dispose()
    except RunnerConfigurationError as error:
        event.update(outcome="configuration_error", failure_category=error.args[0])
        code = 3
    except MigrationError:
        event.update(outcome="configuration_error", failure_category="database_schema")
        code = 3
    except SQLAlchemyError:
        event.update(outcome="database_error", failure_category="database_operation")
        code = 5
    except Exception:
        # No exception text or traceback in automation output.
        event.update(outcome="unexpected_error", failure_category="unexpected")
        code = 6
    event.update(finished_at=utc_now().astimezone(UTC).isoformat(), duration_ms=round((monotonic() - start_tick) * 1000))
    print(json.dumps(event, separators=(",", ":")), flush=True)
    return code


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--database", required=True, type=Path, help="已迁移的 SQLite 文件")
    parser.add_argument("--trigger", choices=("scheduled", "manual"), default="scheduled")
    parser.add_argument("--format", choices=("json",), help="输出单行 JSON 运行结果")
    parser.add_argument("--ranking", choices=("local", "configured"), help="默认本地排序（旧命令除外）")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--status", action="store_true", help="只读查询北京时间当日状态")
    actions.add_argument("--check", action="store_true", help="只读检查数据库和素材文件配置")
    args = parser.parse_args(argv)
    if args.format or args.ranking or args.status or args.check:
        return _run(args)
    return _legacy(args)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
