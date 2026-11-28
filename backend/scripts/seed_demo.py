"""为当前工作区 SQLite 的现有 admin 准备可重复的演示数据。"""

import argparse
import logging
import os
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from uuid import UUID, uuid5

from sqlalchemy import inspect, select
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.business_time import business_day
from app.core.config import BASE_DIR, DATABASE_URL, SQLITE_DB_PATH
from app.db.database import create_db_engine
from app.models import Habit, HabitCheckin, Plan, User

logger = logging.getLogger(__name__)

# 保持 v1 的主键和槽位稳定，以便将来仍能识别并清理这一批数据。
_NAMESPACE = UUID("94167d0f-6242-42d3-ae6a-a5ad9c3b0b65")
_HABITS = (
    ("晨间阅读", "早餐前读 20 分钟，顺手记下一句喜欢的话。", (12, *range(10))),
    ("Python 学习", "用一个小例子复习语法或练习 FastAPI。", (13, 12, 11, *range(7))),
    ("力量训练", "完成深蹲、划船或核心训练。", (12, 9, 7, 4, 2, 0)),
    ("跑步", "慢跑 25 分钟，保持能聊天的配速。", (13, 12, 8, 6, 3, 1)),
    ("护肤打卡", "按早晚流程护肤，白天注意防晒。", (12, 11, 9, 8, 7, 5, 4, 3, 2, 1, 0)),
    ("睡前整理", "收好桌面，写下明天最重要的一件事。", (12, 9, 8, 6, 5, 2, 1, 0)),
    ("书法练习", "临帖一小段，重点练习横竖和留白。", (12, 8, 5, 3, 1)),
    ("英语学习", "跟读一段短音频，复习本周词汇。", (13, 12, 11, 7, 6, 4, 2, 1)),
)

_PLAN_TITLES = (
    "晨间阅读与摘录", "整理 LifeOS 项目", "Python 小练习", "运动训练",
    "整理学习笔记", "准备明日安排", "复习英语听力", "整理本周复盘",
    "检查开发环境和测试记录", "买菜并准备晚饭", "收拾桌面和书架", "挑选下周阅读材料",
)
_PLAN_TIMES = ("09:00", "11:00", "14:30", "17:00", "20:00", None)
# 每个日期的槽位按早到晚排列，布尔值表示完成状态。
_PLAN_DAYS = {
    -14: (True, False), -13: (True, False, True), -12: (True, True, True, True),
    -10: (False, False), -9: (True, True, False), -8: (True, False, True, False),
    -6: (True, True), -5: (False, True, True, False, False), -4: (False, False, True),
    -2: (True, True, True, False), -1: (True, False, True),
    0: (True, True, False, True, False, False),
    1: (False, False, False), 3: (False, False), 7: (False, False, False),
}


@dataclass
class DemoRows:
    habits: dict[str, Habit]
    plans: dict[str, Plan]
    checkins: set[tuple[str, date]]


def _demo_id(user_id: int, resource: str, slot: str) -> str:
    return str(uuid5(_NAMESPACE, f"lifeos-demo-v1:{user_id}:{resource}:{slot}"))


def build_demo(user_id: int, anchor: date) -> DemoRows:
    """以指定工作日为基准，构造数据库模型和打卡主键。"""
    habits = {}
    checkins = set()
    for slot, (name, note, days_ago) in enumerate(_HABITS):
        habit_id = _demo_id(user_id, "habit", str(slot))
        habits[habit_id] = Habit(
            id=habit_id, user_id=user_id, name=name, note=note,
            created_on=anchor - timedelta(days=13),
        )
        checkins.update((habit_id, anchor - timedelta(days=lag)) for lag in days_ago)

    plans = {}
    for offset, statuses in _PLAN_DAYS.items():
        for slot, done in enumerate(statuses):
            plan_id = _demo_id(user_id, "plan", f"{offset}:{slot}")
            without_time = offset % 3 == 0 and slot == len(statuses) - 1
            plans[plan_id] = Plan(
                id=plan_id, user_id=user_id, plan_date=anchor + timedelta(days=offset),
                title=_PLAN_TITLES[(offset * 3 + slot) % len(_PLAN_TITLES)],
                time=None if without_time else _PLAN_TIMES[slot],
                done=done,
            )
    return DemoRows(habits, plans, checkins)


def open_local_database(*, writable: bool) -> Engine:
    """仅打开已有的工作区默认 SQLite 文件，拒绝数据库覆盖配置。"""
    if not (BASE_DIR.parent / ".git").exists() or "DATABASE_URL" in os.environ:
        raise ValueError("仅允许在 Git 工作区使用默认 SQLite，不能设置 DATABASE_URL。")
    for key in ("LIFEOS_ENV", "APP_ENV", "ENVIRONMENT", "ENV", "FASTAPI_ENV", "ENV_FOR_DYNACONF"):
        value = os.environ.get(key)
        if value is not None and value.strip().lower() not in {"development", "dev", "local", "test", "testing"}:
            raise ValueError(f"{key} 未明确指向开发或测试环境。")

    path = SQLITE_DB_PATH
    configured = make_url(DATABASE_URL)
    if (configured.drivername != "sqlite" or configured.query or not configured.database
            or Path(configured.database) != path or not path.is_file()
            or path.resolve() != path or path.stat().st_nlink != 1):
        raise ValueError("数据库必须是工作区中已存在的默认 lifeos.db 文件。")

    mode = "rw" if writable else "ro"
    url = URL.create("sqlite", database=path.as_uri(), query={"mode": mode, "uri": "true"})
    return create_db_engine(url.render_as_string(hide_password=False))


def _existing_demo(db: Session, expected: DemoRows, user_id: int) -> DemoRows:
    habits = {row.id: row for row in db.scalars(select(Habit).where(Habit.id.in_(expected.habits)))}
    plans = {row.id: row for row in db.scalars(select(Plan).where(Plan.id.in_(expected.plans)))}
    if any(row.user_id != user_id for row in (*habits.values(), *plans.values())):
        raise ValueError("发现演示主键归属冲突，已停止。")
    checkins = set(db.execute(
        select(HabitCheckin.habit_id, HabitCheckin.checkin_date)
        .where(HabitCheckin.habit_id.in_(expected.habits))
    ).tuples())
    return DemoRows(habits, plans, checkins)


def _resolve_anchor(existing: DemoRows, template: DemoRows, reference: date) -> date | None:
    anchors = {
        reference + (row.created_on - template.habits[key].created_on)
        for key, row in existing.habits.items()
    } | {
        reference + (row.plan_date - template.plans[key].plan_date)
        for key, row in existing.plans.items()
    }
    if len(anchors) > 1:
        raise ValueError("已有演示记录的基准日期不一致，已停止。")
    return next(iter(anchors), None)


def _cleanup(db: Session, existing: DemoRows, expected: DemoRows) -> None:
    if (any((row.name, row.note) != (expected.habits[key].name, expected.habits[key].note)
            for key, row in existing.habits.items())
            or any((row.title, row.time, row.done) != (
                expected.plans[key].title, expected.plans[key].time, expected.plans[key].done,
            ) for key, row in existing.plans.items())
            or existing.checkins - expected.checkins):
        raise ValueError("演示记录已有自定义内容或额外打卡，已停止清理以保留这些变更。")

    # 精确删除种入的联合主键，再删除这些习惯和计划。
    for habit_id, day in existing.checkins:
        row = db.get(HabitCheckin, (habit_id, day))
        if row is not None:
            db.delete(row)
    db.flush()
    for row in (*existing.habits.values(), *existing.plans.values()):
        db.delete(row)


def _counts(rows: DemoRows) -> tuple[int, int, int]:
    return len(rows.habits), len(rows.checkins), len(rows.plans)


def run_demo(engine: Engine, action: str, requested_date: date | None = None) -> str:
    """在同一事务中识别、填充或清理 admin 的演示批次。"""
    if action not in {"seed", "status", "cleanup"}:
        raise ValueError("未知的演示数据操作。")
    with Session(engine) as db, db.begin():
        connection = db.connection()
        connection.exec_driver_sql("BEGIN" if action == "status" else "BEGIN IMMEDIATE")
        schema = inspect(connection)
        for model in (User, Habit, HabitCheckin, Plan):
            table = model.__table__
            if (not schema.has_table(table.name)
                    or not set(table.columns.keys()).issubset(
                        column["name"] for column in schema.get_columns(table.name)
                    )):
                raise ValueError(f"缺少 {table.name} 表或必要字段，请先核对项目数据库。")

        user_id = db.scalar(select(User.id).where(User.username == "admin"))
        if user_id is None:
            raise ValueError("当前数据库没有现有的 admin 账号。")

        reference = requested_date or business_day()
        template = build_demo(user_id, reference)
        existing = _existing_demo(db, template, user_id)
        current_anchor = _resolve_anchor(existing, template, reference)
        if current_anchor and requested_date and current_anchor != requested_date:
            raise ValueError(f"已有演示批次以 {current_anchor} 为基准，请先检查现有批次。")
        anchor = current_anchor or reference
        expected = template if anchor == reference else build_demo(user_id, anchor)

        if action == "cleanup":
            _cleanup(db, existing, expected)
            label, counts = "已清理（习惯/打卡/计划）", _counts(existing)
        elif action == "seed":
            habits = [row for key, row in expected.habits.items() if key not in existing.habits]
            plans = [row for key, row in expected.plans.items() if key not in existing.plans]
            checkins = expected.checkins - existing.checkins
            db.add_all(habits)
            db.flush()
            db.add_all(HabitCheckin(habit_id=key, checkin_date=day) for key, day in sorted(checkins))
            db.add_all(plans)
            label, counts = "已新增（习惯/打卡/计划）", (len(habits), len(checkins), len(plans))
        else:
            label, counts = "现有（习惯/种入打卡/计划）", (
                len(existing.habits), len(existing.checkins & expected.checkins), len(existing.plans),
            )

    date_label = str(anchor) if current_anchor or action == "seed" else "无"
    return f"admin (id={user_id}) | 基准日 {date_label} | {label} {' / '.join(map(str, counts))}"


def main() -> int:
    """解析显式的本地开发确认及操作方式。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("seed", "status", "cleanup"))
    parser.add_argument("--local-dev", action="store_true", help="确认默认 SQLite 仅用于本地开发")
    parser.add_argument("--date", type=date.fromisoformat, help="首次生成的基准日，默认本机今天")
    args = parser.parse_args()
    if not args.local_dev:
        parser.error("必须显式传入 --local-dev。")

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    engine = None
    try:
        engine = open_local_database(writable=args.action != "status")
        logger.info("%s", run_demo(engine, args.action, args.date))
    except (ValueError, OSError, OverflowError) as exc:
        logger.error("%s", exc)
        return 1
    except SQLAlchemyError:
        logger.error("数据库操作失败，未提交的变更已回滚。")
        return 1
    finally:
        if engine is not None:
            engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
