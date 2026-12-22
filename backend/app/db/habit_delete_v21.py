"""V21 effective-habit soft delete.

Until v20 only a never-effective draft habit could enter the recycle bin:
two triggers aborted setting ``habits.deleted_at`` while rule versions,
check-ins or links existed. The edit dialog now offers deletion for every
habit, so an effective habit soft-deletes with rules, check-ins and links
retained and restores with history intact. The guard triggers stay in
place by name (frozen validators compare trigger sets) but never fire;
the audit trigger still requires a soft-delete / restore event, and purge
guards still protect rule history from final recovery.
"""

from sqlalchemy.engine import Connection

from app.db.core_entities_v10 import _trigger

TABLES = frozenset()

TRIGGERS = {
    "v12_habit_trash_references": _trigger(
        "v12_habit_trash_references", "habits", "UPDATE", "0",
        "Habit still has rules or references"),
    "v14_habit_goal_trash_guard": _trigger(
        "v14_habit_goal_trash_guard", "habits", "UPDATE", "0",
        "Habit has Goal references"),
}


def upgrade(connection: Connection) -> None:
    for name, sql in TRIGGERS.items():
        connection.exec_driver_sql(f"DROP TRIGGER {name}")
        connection.exec_driver_sql(sql)


def validate(connection: Connection) -> bool:
    actual = dict(connection.exec_driver_sql(
        "SELECT name, sql FROM sqlite_schema WHERE type = 'trigger' AND name IN (?, ?)",
        tuple(TRIGGERS),
    ).all())
    return all(
        " ".join(actual.get(name, "").split()) == " ".join(sql.split())
        for name, sql in TRIGGERS.items()
    )
