"""Frozen v12 SQLite schema for Habit associations and check-in provenance."""

from datetime import UTC, datetime
from hashlib import sha256
from json import dumps
from uuid import uuid4

from sqlalchemy.engine import Connection

from app.db import task_entities_v11 as v11
from app.db.core_entities_v10 import _has_unavailable_parent, _owner_fk, _trigger


NEW_TABLES = frozenset({"plan_habits", "task_habits", "habit_checkin_sources"})
_REBUILT = ("audit_events", "tasks", "plan_tasks", "daily_plan_arrangements", "habit_checkins")
_HABIT_DELETED = "deleted_at INTEGER CHECK (deleted_at IS NULL OR typeof(deleted_at) = 'integer')"
_EXTENDED_KIND = """((subject_kind = 'task' AND (event_type GLOB 'task.*' OR event_type = 'migration.baseline'))
        OR (subject_kind = 'habit' AND event_type IN ('habit.checkin','habit.cancel','habit.soft-delete',
                                                     'habit.restore-from-trash','migration.baseline'))
        OR (subject_kind = 'plan_habit' AND event_type IN ('plan_habit.link','plan_habit.unlink'))
        OR (subject_kind = 'task_habit' AND event_type IN ('task_habit.link','task_habit.unlink')))"""
EVENT_CHECKS = tuple(
    {
        "subject_kind = 'task'": _EXTENDED_KIND,
        f"event_type IN ({v11._EVENT_TYPES}, 'migration.baseline')":
            f"event_type IN ({v11._EVENT_TYPES}, 'migration.baseline', 'habit.checkin','habit.cancel',"
            "'habit.soft-delete','habit.restore-from-trash','plan_habit.link','plan_habit.unlink',"
            "'task_habit.link','task_habit.unlink')",
        f"business_date IS {v11._BUSINESS_DAY}": f"subject_kind = 'habit' OR business_date IS {v11._BUSINESS_DAY}",
    }.get(check, check.replace("event_type <> 'migration.baseline' OR", "event_type <> 'migration.baseline' OR subject_kind <> 'task' OR"))
    for check in v11.EVENT_CHECKS
)
_AUDIT = v11._TABLES["audit_events"].split(",\n    CHECK", 1)[0] + "".join(
    f",\n    CHECK ({check})" for check in EVENT_CHECKS
) + "\n)"
CHECKIN_SQL = f"""CREATE TABLE habit_checkins (
    habit_id VARCHAR(36) NOT NULL, checkin_date DATE NOT NULL, completed BOOLEAN NOT NULL DEFAULT 1,
    created_at DATETIME, updated_at DATETIME, {v11._OWNER},
    PRIMARY KEY (habit_id, checkin_date), UNIQUE (habit_id, checkin_date, user_id),
    {_owner_fk("habit_id", "habits")}, CHECK (completed IN (0, 1))
)"""
_EDGE_SQL = {
    "plan_habits": f"""CREATE TABLE plan_habits (
        plan_id TEXT NOT NULL, habit_id VARCHAR(36) NOT NULL, phase_id TEXT, {v11._OWNER},
        PRIMARY KEY (plan_id, habit_id), {_owner_fk("plan_id", "project_plans")}, {_owner_fk("habit_id", "habits")},
        FOREIGN KEY (phase_id, plan_id, user_id) REFERENCES plan_phases(id, plan_id, user_id) ON DELETE RESTRICT
    )""",
    "task_habits": f"""CREATE TABLE task_habits (
        task_id VARCHAR(36) NOT NULL, habit_id VARCHAR(36) NOT NULL, {v11._OWNER},
        PRIMARY KEY (task_id, habit_id), {_owner_fk("task_id", "tasks")}, {_owner_fk("habit_id", "habits")}
    )""",
}
SOURCE_CHECKS = ("kind IN ('manual','task','legacy')", "effect IN ('generated','supported')")
_SOURCE_SQL = v11._table(
    "habit_checkin_sources", f"""source_event_id TEXT NOT NULL, habit_id VARCHAR(36) NOT NULL,
    checkin_date DATE NOT NULL, kind TEXT NOT NULL, effect TEXT NOT NULL, released_by TEXT, {v11._OWNER},
    PRIMARY KEY (source_event_id, habit_id, checkin_date),
    {_owner_fk("source_event_id", "audit_events")}, {_owner_fk("released_by", "audit_events")},
    FOREIGN KEY (habit_id, checkin_date, user_id)
        REFERENCES habit_checkins(habit_id, checkin_date, user_id) ON DELETE RESTRICT""", SOURCE_CHECKS,
)
_TABLES = {
    **v11._TABLES, "audit_events": _AUDIT, "habit_checkins": CHECKIN_SQL, **_EDGE_SQL,
    "habit_checkin_sources": _SOURCE_SQL,
}
_INDEXES = (
    *(sql + " WHERE subject_kind = 'task'" if " ux_audit_task_transition " in sql else sql for sql in v11._INDEXES),
    "CREATE INDEX ix_checkins_user_day ON habit_checkins (user_id, checkin_date)",
    "CREATE INDEX ix_plan_habits_plan ON plan_habits (plan_id, user_id)",
    "CREATE INDEX ix_plan_habits_habit ON plan_habits (habit_id, user_id)",
    "CREATE INDEX ix_plan_habits_phase ON plan_habits (phase_id, plan_id, user_id)",
    "CREATE INDEX ix_task_habits_task ON task_habits (task_id, user_id)",
    "CREATE INDEX ix_task_habits_habit ON task_habits (habit_id, user_id)",
    "CREATE INDEX ix_habit_sources_day ON habit_checkin_sources (user_id, habit_id, checkin_date)",
    "CREATE INDEX ix_habit_sources_event ON habit_checkin_sources (source_event_id, user_id)",
    "CREATE INDEX ix_habit_sources_release ON habit_checkin_sources (released_by, user_id)",
    "CREATE UNIQUE INDEX ux_habit_sources_manual ON habit_checkin_sources (user_id,habit_id,checkin_date)"
    " WHERE kind='manual' AND released_by IS NULL",
    "CREATE UNIQUE INDEX ux_habit_sources_task ON habit_checkin_sources (user_id,source_event_id,habit_id)"
    " WHERE kind='task'",
)
_PLAN_PARENT = " OR ".join(_has_unavailable_parent(column, table) for column, table in (
    ("plan_id", "project_plans"), ("phase_id", "plan_phases"), ("habit_id", "habits"),
))
_TASK_PARENT = " OR ".join(_has_unavailable_parent(column, table) for column, table in (
    ("task_id", "tasks"), ("habit_id", "habits"),
))
_SOURCE = "habit_checkin_sources"
_ACTIVE = f"""EXISTS (SELECT 1 FROM {_SOURCE} s WHERE s.habit_id=NEW.habit_id
    AND s.checkin_date=NEW.checkin_date AND s.user_id=NEW.user_id AND s.released_by IS NULL)"""
_SOURCE_TARGET = """e.user_id=NEW.user_id AND e.business_date=NEW.checkin_date AND (
    (NEW.kind='manual' AND e.event_type='habit.checkin' AND e.actor_kind='user' AND e.subject_key=NEW.habit_id
        AND json_extract(e.after_json,'$.manual_source_created') IS 1)
    OR (NEW.kind='legacy' AND e.event_type='migration.baseline' AND e.subject_kind='habit'
        AND e.subject_key=NEW.habit_id AND NEW.effect='generated')
    OR (NEW.kind='task' AND e.event_type='task.complete'
        AND EXISTS (SELECT 1 FROM task_habits h JOIN tasks t ON t.id=h.task_id AND t.user_id=h.user_id
                    WHERE h.user_id=NEW.user_id AND h.habit_id=NEW.habit_id AND h.task_id=e.subject_key
                      AND t.current_completion_id=e.id AND t.completed_at=e.recorded_at)
        AND EXISTS (SELECT 1 FROM json_each(e.result_json,'$.habit_results') AS item
                    WHERE json_extract(item.value,'$.habit_id')=NEW.habit_id
                      AND json_extract(item.value,'$.status')=NEW.effect)))"""
_RELEASE_TARGET = """e.user_id=NEW.user_id AND (
    (e.event_type='habit.cancel' AND e.actor_kind='user' AND e.subject_key=NEW.habit_id AND e.business_date=NEW.checkin_date
        AND EXISTS (SELECT 1 FROM json_each(e.result_json,'$.released_source_ids') item WHERE item.value=NEW.source_event_id))
    OR (NEW.kind='task' AND e.event_type='task.reopen' AND e.related_event_id=NEW.source_event_id
        AND EXISTS (SELECT 1 FROM tasks t WHERE t.id=e.subject_key AND t.user_id=NEW.user_id
                    AND t.outcome='open' AND t.revision=json_extract(e.after_json,'$.revision'))
        AND EXISTS (SELECT 1 FROM json_each(e.result_json,'$.habit_results') AS item
                    WHERE json_extract(item.value,'$.habit_id')=NEW.habit_id
                      AND (json_extract(item.value,'$.status')='reverted'
                           OR json_extract(item.value,'$.reason')='other_sources'))))"""


def _source_projection(event: str) -> str:
    return f"""CREATE TRIGGER v12_source_project_{event.lower()} AFTER {event} ON {_SOURCE}
        BEGIN UPDATE habit_checkins SET completed=({_ACTIVE}) WHERE habit_id=NEW.habit_id
            AND checkin_date=NEW.checkin_date AND user_id=NEW.user_id AND completed IS NOT ({_ACTIVE}); END"""


_TRIGGERS = (
    *(sql.replace("WHEN NEW.event_type <> 'migration.baseline'", "WHEN NEW.subject_kind = 'task' AND NEW.event_type <> 'migration.baseline'")
      if " v11_audit_live_task " in sql else sql for sql in v11._TRIGGERS),
    v11._identity_trigger("habits", "id", "user_id").replace("v11_habits", "v12_habits"),
    v11._identity_trigger("habit_checkins", "habit_id", "checkin_date", "user_id").replace("v11_habit_checkins", "v12_habit_checkins"),
    v11._identity_trigger("plan_habits", "plan_id", "habit_id", "user_id").replace("v11_plan_habits", "v12_plan_habits"),
    v11._identity_trigger("task_habits", "task_id", "habit_id", "user_id").replace("v11_task_habits", "v12_task_habits"),
    _trigger("v12_habits_retention", "habits", "DELETE", v11._RETENTION, "30-day recovery period"),
    _trigger("v12_plan_habits_parent", "plan_habits", "INSERT", _PLAN_PARENT, "soft-deleted parent"),
    _trigger("v12_plan_habits_phase", "plan_habits", "UPDATE",
             f"NEW.phase_id IS NOT NULL AND OLD.phase_id IS NOT NEW.phase_id AND ({_PLAN_PARENT})", "soft-deleted parent"),
    _trigger("v12_task_habits_parent", "task_habits", "INSERT", _TASK_PARENT, "soft-deleted parent"),
    _trigger("v12_source_no_delete", _SOURCE, "DELETE", "1", "immutable habit source"),
    _trigger("v12_source_insert", _SOURCE, "INSERT",
             f"NEW.released_by IS NOT NULL OR NOT EXISTS (SELECT 1 FROM audit_events e "
             f"WHERE e.id=NEW.source_event_id AND ({_SOURCE_TARGET}))"
             " OR (NEW.kind<>'legacy' AND NEW.effect IS NOT (SELECT CASE WHEN completed=1 THEN 'supported'"
             " ELSE 'generated' END FROM habit_checkins WHERE habit_id=NEW.habit_id"
             " AND checkin_date=NEW.checkin_date AND user_id=NEW.user_id))", "invalid habit source event"),
    _trigger("v12_source_release", _SOURCE, "UPDATE", f"""OLD.released_by IS NOT NULL OR NEW.released_by IS NULL
        OR OLD.source_event_id IS NOT NEW.source_event_id OR OLD.habit_id IS NOT NEW.habit_id
        OR OLD.user_id IS NOT NEW.user_id OR OLD.checkin_date IS NOT NEW.checkin_date
        OR OLD.kind IS NOT NEW.kind OR OLD.effect IS NOT NEW.effect
        OR NOT EXISTS (SELECT 1 FROM audit_events e WHERE e.id=NEW.released_by AND ({_RELEASE_TARGET}))""",
             "invalid habit source release"),
    _source_projection("INSERT"), _source_projection("UPDATE"),
    _trigger("v12_checkin_insert_pending", "habit_checkins", "INSERT", "NEW.completed<>0",
             "completed check-in requires a source"),
    _trigger("v12_checkin_source_projection", "habit_checkins", "UPDATE",
             f"NEW.completed IS NOT OLD.completed AND NEW.completed IS NOT ({_ACTIVE})", "check-in disagrees with sources"),
    _trigger("v12_habit_trash_audit", "habits", "UPDATE", """OLD.deleted_at IS NOT NEW.deleted_at AND NOT EXISTS (
        SELECT 1 FROM audit_events e WHERE e.user_id=NEW.user_id AND e.subject_kind='habit' AND e.subject_key=NEW.id
        AND ((e.event_type='habit.soft-delete' AND OLD.deleted_at IS NULL AND e.recorded_at=NEW.deleted_at)
             OR (e.event_type='habit.restore-from-trash' AND NEW.deleted_at IS NULL
                 AND json_extract(e.before_json,'$.deleted_at') IS OLD.deleted_at)))""", "missing Habit recovery event"),
    _trigger("v12_habit_trash_references", "habits", "UPDATE",
             "OLD.deleted_at IS NULL AND NEW.deleted_at IS NOT NULL AND (" + " OR ".join(
                 f"EXISTS (SELECT 1 FROM {table} WHERE habit_id=NEW.id)" for table in
                 ("habit_rule_versions", "habit_checkins", "habit_plan_links", "plan_habits", "task_habits")
             ) + ")", "Habit still has rules or references"),
)


def upgrade(connection: Connection, checkin_triggers: tuple[str, ...]) -> None:
    """Rebuild the referenced audit table and check-ins under the migrator's transaction."""
    # Drop only frozen v11 DDL objects. Renaming would otherwise rewrite their referenced names.
    for sql in v11._TRIGGERS:
        connection.exec_driver_sql(f"DROP TRIGGER {sql.split()[2]}")
    for sql in v11._INDEXES:
        connection.exec_driver_sql(f"DROP INDEX {sql.split(' INDEX ', 1)[1].split()[0]}")
    for sql in checkin_triggers:
        connection.exec_driver_sql(f"DROP TRIGGER {sql.split()[2]}")
    for table in reversed(_REBUILT):
        connection.exec_driver_sql(f"ALTER TABLE {table} RENAME TO {table}_v11")
    connection.exec_driver_sql(f"ALTER TABLE habits ADD COLUMN {_HABIT_DELETED}")
    for sql in _TABLES.values():
        connection.exec_driver_sql(sql)
    for table in _REBUILT[:-1]:
        connection.exec_driver_sql(f"INSERT INTO {table} SELECT * FROM {table}_v11")
    connection.exec_driver_sql("""INSERT INTO habit_checkins
        SELECT c.*,h.user_id FROM habit_checkins_v11 c JOIN habits h ON h.id=c.habit_id""")
    for table in reversed(_REBUILT[1:]):
        connection.exec_driver_sql(f"DROP TABLE {table}_v11")
    # v11 related events only reference roots. Release those old child rows after the copy.
    connection.exec_driver_sql("DELETE FROM audit_events_v11 WHERE related_event_id IS NOT NULL")
    connection.exec_driver_sql("DROP TABLE audit_events_v11")
    now = v11.epoch_microseconds(datetime.now(UTC))
    for habit_id, day, user_id in connection.exec_driver_sql(
        "SELECT habit_id,checkin_date,user_id FROM habit_checkins WHERE completed=1",
    ).all():
        event_id = str(uuid4())
        body = dumps({"completed": True, "original_source": "unknown", "original_recorded_at": None})
        connection.exec_driver_sql("""INSERT INTO audit_events
            (id,user_id,event_type,subject_kind,subject_key,business_date,recorded_at,actor_kind,request_hash,result_json,after_json)
            VALUES (?,?,'migration.baseline','habit',?,?,?,'migration',?,?,?)""",
            (event_id, user_id, habit_id, day, now, sha256(body.encode()).hexdigest(), body, body))
        connection.exec_driver_sql(f"""INSERT INTO {_SOURCE}
            (source_event_id,habit_id,checkin_date,kind,effect,user_id) VALUES (?,?,?,'legacy','generated',?)""",
            (event_id, habit_id, day, user_id))
    for sql in (*_INDEXES, *_TRIGGERS, *checkin_triggers):
        connection.exec_driver_sql(sql)


def validate(connection: Connection) -> bool:
    """Validate v12 SQL alongside all unmodified prior-version checks."""
    expected = {**_TABLES, **{sql.split(" INDEX ", 1)[1].split()[0]: sql for sql in _INDEXES},
                **{sql.split()[2]: sql for sql in _TRIGGERS}}
    actual = dict(connection.exec_driver_sql("SELECT name,sql FROM sqlite_schema WHERE sql IS NOT NULL").all())
    return (_HABIT_DELETED in actual.get("habits", "")
            and all(" ".join(actual.get(name, "").split()) == " ".join(sql.split()) for name, sql in expected.items()))
