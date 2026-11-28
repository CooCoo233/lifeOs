"""SQLite v11 DDL and B1 legacy completion migration."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from json import dumps
from uuid import uuid4

from sqlalchemy.engine import Connection

from app.core.business_time import SHANGHAI, business_day
from app.db.core_entities_v10 import RECOVERY_CHECKS, _day, _has_unavailable_parent, _owner_fk, _trigger


EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
TASK_ACTIONS = ("complete", "reopen", "skip", "restore-skip", "soft-delete", "restore-from-trash")
_EVENT_TYPES = ", ".join(f"'task.{action}'" for action in TASK_ACTIONS)
_RECOVERABLE = "deleted_at INTEGER, revision INTEGER NOT NULL DEFAULT 1"
_OWNER = "user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT"
_IDENTITY = f"id TEXT NOT NULL PRIMARY KEY, {_OWNER}"
_SECONDS = "(recorded_at / 1000000 - (recorded_at % 1000000 < 0))"
_BUSINESS_DAY = f"date({_SECONDS}, 'unixepoch', '+8 hours')"
_COMPLETION_ISO = (
    f"strftime('%Y-%m-%dT%H:%M:%S', {_SECONDS}, 'unixepoch')"
    " || printf('.%06dZ', (recorded_at % 1000000 + 1000000) % 1000000)"
)
_WHITESPACE = "char(9,10,11,12,13,28,29,30,31,32,133,160,5760,8192,8193,8194,8195,8196,8197,8198,8199,8200,8201,8202,8232,8233,8239,8287,12288)"


def _json_object(column: str) -> str:
    return f"CASE WHEN json_valid({column}) THEN json_type({column}) = 'object' ELSE 0 END"


TASK_CHECKS = (
    *RECOVERY_CHECKS,
    f"title = trim(title, {_WHITESPACE}) AND length(title) BETWEEN 1 AND 40 AND instr(title, char(0)) = 0",
    "note IS NULL OR (length(note) <= 60 AND instr(note, char(0)) = 0)",
    "description IS NULL OR (length(description) <= 60 AND instr(description, char(0)) = 0)",
    "priority IN ('high','medium','low')",
    "life IN ('not_started','in_progress','on_hold','archived')",
    "outcome IN ('open','pending','completed','skipped')",
    _day("due", optional=True), _day("scheduled_date", optional=True), _day("remind_on", optional=True),
    """(outcome = 'completed' AND current_completion_id IS NOT NULL
        AND ((completion_time_known = 1 AND typeof(completed_at) = 'integer')
             OR (completion_time_known = 0 AND completed_at IS NULL)))
        OR (outcome <> 'completed' AND current_completion_id IS NULL
            AND completion_time_known = 0 AND completed_at IS NULL)""",
)
ARRANGEMENT_CHECKS = (
    *RECOVERY_CHECKS,
    _day("arrangement_date"),
    "time IS NULL OR (time GLOB '[0-2][0-9]:[0-5][0-9]' AND substr(time, 1, 2) <= '23')",
)
EVENT_CHECKS = (
    "subject_kind = 'task'",
    "length(subject_key) > 0",
    f"event_type IN ({_EVENT_TYPES}, 'migration.baseline')",
    "actor_kind IN ('user','system','migration')",
    "(event_type = 'migration.baseline') = (actor_kind = 'migration')",
    "event_type <> 'task.complete' OR actor_kind = 'user'",
    "typeof(recorded_at) = 'integer'",
    _day("business_date"),
    f"business_date IS {_BUSINESS_DAY}",
    "length(request_hash) = 64 AND request_hash NOT GLOB '*[^0-9a-f]*'",
    _json_object("result_json"),
    f"before_json IS NULL OR ({_json_object('before_json')})",
    _json_object("after_json"),
    f"event_type <> 'task.complete' OR (json_extract(result_json, '$.completed_at') IS ({_COMPLETION_ISO}) "
    "AND json_extract(result_json, '$.business_date') IS business_date)",
    "event_type <> 'migration.baseline' OR (json_type(result_json, '$.completed_at') IS 'null' "
    "AND json_extract(result_json, '$.legacy_status') IS 'done')",
    "(event_type IN ('task.reopen','task.restore-skip')) = (related_event_id IS NOT NULL)",
)


def _table(name: str, definitions: str, checks: tuple[str, ...]) -> str:
    constraints = "".join(f",\n    CHECK ({check})" for check in checks)
    return f"CREATE TABLE {name} (\n    {definitions}{constraints}\n)"


_TABLES = {
    "audit_events": _table(
        "audit_events", f"""{_IDENTITY},
        event_type TEXT NOT NULL, subject_kind TEXT NOT NULL, subject_key TEXT NOT NULL,
        business_date TEXT NOT NULL, recorded_at INTEGER NOT NULL, actor_kind TEXT NOT NULL,
        request_hash TEXT NOT NULL, result_json TEXT NOT NULL, before_json TEXT, after_json TEXT NOT NULL,
        related_event_id TEXT, UNIQUE (id, user_id),
        {_owner_fk("related_event_id", "audit_events")}""", EVENT_CHECKS,
    ),
    "tasks": _table(
        "tasks", f"""id VARCHAR(36) NOT NULL PRIMARY KEY, {_OWNER},
        title VARCHAR(40) NOT NULL, priority VARCHAR(6) NOT NULL DEFAULT 'medium',
        due DATE, note TEXT, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
        description TEXT, scheduled_date TEXT, category_id TEXT, life TEXT NOT NULL DEFAULT 'not_started',
        outcome TEXT NOT NULL DEFAULT 'open', completed_at INTEGER, remind_on TEXT,
        completion_time_known INTEGER NOT NULL DEFAULT 0, current_completion_id TEXT,
        {_RECOVERABLE}, UNIQUE (id, user_id),
        {_owner_fk("category_id", "categories")}, {_owner_fk("current_completion_id", "audit_events")}""", TASK_CHECKS,
    ),
    "plan_tasks": _table(
        "plan_tasks", f"""plan_id TEXT NOT NULL, task_id VARCHAR(36) NOT NULL, phase_id TEXT, {_OWNER},
        PRIMARY KEY (plan_id, task_id), {_owner_fk("plan_id", "project_plans")}, {_owner_fk("task_id", "tasks")},
        FOREIGN KEY (phase_id, plan_id, user_id) REFERENCES plan_phases(id, plan_id, user_id) ON DELETE RESTRICT""", (),
    ),
    "daily_plan_arrangements": _table(
        "daily_plan_arrangements", f"""{_IDENTITY}, task_id VARCHAR(36) NOT NULL, arrangement_date TEXT NOT NULL,
        time TEXT, {_RECOVERABLE}, UNIQUE (id, user_id), {_owner_fk("task_id", "tasks")}""", ARRANGEMENT_CHECKS,
    ),
}
TABLES = frozenset(_TABLES)
_INDEXES = (
    "CREATE INDEX ix_tasks_user_due ON tasks (user_id, due)",
    "CREATE INDEX ix_tasks_user_scheduled ON tasks (user_id, scheduled_date)",
    "CREATE INDEX ix_tasks_category ON tasks (category_id, user_id)",
    "CREATE INDEX ix_tasks_completion ON tasks (current_completion_id, user_id)",
    "CREATE INDEX ix_plan_tasks_plan ON plan_tasks (plan_id, user_id)",
    "CREATE INDEX ix_plan_tasks_task ON plan_tasks (task_id, user_id)",
    "CREATE INDEX ix_plan_tasks_phase ON plan_tasks (phase_id, plan_id, user_id)",
    "CREATE INDEX ix_plan_tasks_user ON plan_tasks (user_id)",
    "CREATE INDEX ix_arrangements_user_day ON daily_plan_arrangements (user_id, arrangement_date)",
    "CREATE INDEX ix_arrangements_task ON daily_plan_arrangements (task_id, user_id)",
    "CREATE UNIQUE INDEX ux_arrangements_active ON daily_plan_arrangements (user_id, task_id, arrangement_date)"
    " WHERE deleted_at IS NULL",
    "CREATE INDEX ix_audit_subject ON audit_events (user_id, subject_kind, subject_key, recorded_at, id)",
    "CREATE INDEX ix_audit_related ON audit_events (related_event_id, user_id)",
    "CREATE UNIQUE INDEX ux_audit_consumed_target ON audit_events (related_event_id, user_id)"
    " WHERE event_type IN ('task.reopen','task.restore-skip')",
    "CREATE UNIQUE INDEX ux_audit_task_transition ON audit_events"
    " (user_id, subject_key, json_extract(after_json, '$.revision'))",
)

_TASK_EVENT = """e.user_id = NEW.user_id AND e.subject_kind = 'task' AND e.subject_key = NEW.id"""
_TRANSITION_EVENT = f"""{_TASK_EVENT}
    AND json_extract(e.before_json, '$.revision') IS OLD.revision
    AND json_extract(e.before_json, '$.outcome') IS OLD.outcome
    AND json_extract(e.after_json, '$.revision') IS NEW.revision
    AND json_extract(e.after_json, '$.life') IS NEW.life
    AND json_extract(e.after_json, '$.outcome') IS NEW.outcome"""


def _requires_event(condition: str, name: str, match: str) -> str:
    return _trigger(f"v11_tasks_{name}", "tasks", "UPDATE",
                    f"({condition}) AND (NEW.revision <> OLD.revision + 1 OR NOT EXISTS ("
                    f"SELECT 1 FROM audit_events e WHERE {_TRANSITION_EVENT} AND {match}))",
                    f"missing task {name} event")


def _identity_trigger(table: str, *columns: str) -> str:
    difference = " OR ".join(f"OLD.{column} IS NOT NEW.{column}" for column in columns)
    return _trigger(f"v11_{table}_identity", table, "UPDATE", difference, "immutable identity")


_RETENTION = "OLD.deleted_at IS NULL OR OLD.deleted_at > (CAST(strftime('%s','now') AS INTEGER) - 2592000) * 1000000"
_PLAN_TASK_PARENT = " OR ".join(_has_unavailable_parent(column, table) for column, table in (
    ("plan_id", "project_plans"), ("task_id", "tasks"), ("phase_id", "plan_phases"),
))
_CATEGORY = _has_unavailable_parent("category_id", "categories")
_ARRANGEMENT_PARENT = _has_unavailable_parent("task_id", "tasks")
_TRIGGERS = (
    _identity_trigger("tasks", "id", "user_id"),
    _identity_trigger("daily_plan_arrangements", "id", "user_id", "task_id"),
    _identity_trigger("plan_tasks", "plan_id", "task_id", "user_id"),
    _trigger("v11_tasks_retention", "tasks", "DELETE", _RETENTION, "30-day recovery period"),
    _trigger("v11_arrangements_retention", "daily_plan_arrangements", "DELETE", _RETENTION, "30-day recovery period"),
    _trigger("v11_tasks_category_insert", "tasks", "INSERT", _CATEGORY, "unavailable category"),
    _trigger("v11_tasks_category_update", "tasks", "UPDATE",
             f"OLD.category_id IS NOT NEW.category_id AND {_CATEGORY}", "unavailable category"),
    _trigger("v11_plan_tasks_parent_insert", "plan_tasks", "INSERT", _PLAN_TASK_PARENT, "soft-deleted parent"),
    _trigger("v11_plan_tasks_phase_update", "plan_tasks", "UPDATE",
             f"NEW.phase_id IS NOT NULL AND OLD.phase_id IS NOT NEW.phase_id AND ({_PLAN_TASK_PARENT})",
             "soft-deleted parent"),
    _trigger("v11_arrangements_parent_insert", "daily_plan_arrangements", "INSERT", _ARRANGEMENT_PARENT,
             "soft-deleted parent"),
    _trigger("v11_audit_update", "audit_events", "UPDATE", "1", "immutable audit event"),
    _trigger("v11_audit_delete", "audit_events", "DELETE", "1", "immutable audit event"),
    _trigger("v11_audit_replace", "audit_events", "INSERT",
             "EXISTS (SELECT 1 FROM audit_events WHERE id = NEW.id)", "immutable audit event"),
    _trigger("v11_audit_no_new_baseline", "audit_events", "INSERT",
             "NEW.event_type = 'migration.baseline'", "legacy baselines are migration-only"),
    _trigger("v11_audit_related_subject", "audit_events", "INSERT", f"""NEW.related_event_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM audit_events e WHERE e.id = NEW.related_event_id AND e.user_id = NEW.user_id
        AND e.subject_kind = NEW.subject_kind AND e.subject_key = NEW.subject_key
        AND ((NEW.event_type = 'task.reopen' AND e.event_type IN ('task.complete','migration.baseline'))
             OR (NEW.event_type = 'task.restore-skip' AND e.event_type = 'task.skip')))""", "invalid audit target"),
    _trigger("v11_audit_live_task", "audit_events", "INSERT", """NEW.event_type <> 'migration.baseline'
        AND NOT EXISTS (SELECT 1 FROM tasks t WHERE t.id = NEW.subject_key AND t.user_id = NEW.user_id
        AND json_extract(NEW.before_json, '$.revision') IS t.revision
        AND json_extract(NEW.before_json, '$.life') IS t.life AND json_extract(NEW.before_json, '$.outcome') IS t.outcome
        AND json_extract(NEW.after_json, '$.revision') IS t.revision + 1)""", "invalid task event revision"),
    _trigger("v11_tasks_initial_outcome", "tasks", "INSERT",
             "NEW.outcome IN ('completed','skipped') OR NEW.deleted_at IS NOT NULL", "invalid initial task state"),
    _trigger("v11_tasks_revision", "tasks", "UPDATE",
             "NEW.revision < OLD.revision", "task revision cannot decrease"),
    _requires_event("NEW.outcome = 'completed' AND (OLD.outcome <> 'completed' OR "
                    "OLD.current_completion_id IS NOT NEW.current_completion_id OR OLD.completed_at IS NOT NEW.completed_at)",
                    "complete", "OLD.outcome IN ('open','pending') AND e.id = NEW.current_completion_id"
                    " AND e.event_type = 'task.complete' AND e.recorded_at = NEW.completed_at"),
    _requires_event("OLD.outcome = 'completed' AND NEW.outcome <> 'completed'", "reopen",
                    "NEW.outcome = 'open' AND e.event_type = 'task.reopen' AND e.related_event_id = OLD.current_completion_id"),
    _requires_event("NEW.outcome = 'skipped' AND OLD.outcome <> 'skipped'", "skip",
                    "OLD.outcome IN ('open','pending') AND e.event_type = 'task.skip'"),
    _requires_event("OLD.outcome = 'skipped' AND NEW.outcome <> 'skipped'", "restore_skip",
                    "NEW.outcome = 'open' AND NEW.life IN ('not_started','in_progress') AND e.event_type = 'task.restore-skip'"
                    " AND e.related_event_id = (SELECT id FROM audit_events WHERE user_id = OLD.user_id"
                    " AND subject_key = OLD.id AND event_type = 'task.skip'"
                    " ORDER BY json_extract(after_json, '$.revision') DESC LIMIT 1)"),
    _requires_event("OLD.deleted_at IS NOT NEW.deleted_at", "trash",
                    "((OLD.deleted_at IS NULL AND e.event_type = 'task.soft-delete' AND e.recorded_at = NEW.deleted_at)"
                    " OR (NEW.deleted_at IS NULL AND e.event_type = 'task.restore-from-trash'))"),
)


def epoch_microseconds(value: datetime) -> int:
    """Convert UTC timestamps without losing subsecond precision."""
    return (value - EPOCH) // timedelta(microseconds=1)


def upgrade(connection: Connection) -> None:
    """Rebuild tasks with unchanged identities and immutable B1 evidence."""
    connection.exec_driver_sql(_TABLES["audit_events"])
    connection.exec_driver_sql("ALTER TABLE tasks RENAME TO tasks_v10")
    connection.exec_driver_sql(_TABLES["tasks"])
    now = datetime.now(UTC)
    baselines = []
    for task_id, user_id in connection.exec_driver_sql("SELECT id, user_id FROM tasks_v10 WHERE status = 'done'"):
        original = dumps({"task_id": task_id, "legacy_status": "done", "completed_at": None}, sort_keys=True)
        after = dumps({"life": "not_started", "outcome": "completed", "revision": 1})
        baselines.append((str(uuid4()), user_id, task_id, business_day(now).isoformat(),
                          epoch_microseconds(now), sha256(original.encode()).hexdigest(), original, original, after))
    if baselines:
        connection.exec_driver_sql("""INSERT INTO audit_events
            (id,user_id,subject_key,business_date,recorded_at,request_hash,result_json,before_json,after_json,
             event_type,subject_kind,actor_kind)
            VALUES (?,?,?,?,?,?,?,?,?,'migration.baseline','task','migration')""", baselines)
    connection.exec_driver_sql("""INSERT INTO tasks
        (id,user_id,title,priority,due,note,created_at,updated_at,life,outcome,current_completion_id)
        SELECT t.id,t.user_id,t.title,t.priority,t.due,t.note,t.created_at,t.updated_at,
            CASE t.status WHEN 'doing' THEN 'in_progress' ELSE 'not_started' END,
            CASE t.status WHEN 'done' THEN 'completed' ELSE 'open' END, e.id
        FROM tasks_v10 t LEFT JOIN audit_events e ON e.user_id=t.user_id AND e.subject_key=t.id""")
    connection.exec_driver_sql("DROP TABLE tasks_v10")
    for table in ("plan_tasks", "daily_plan_arrangements"):
        connection.exec_driver_sql(_TABLES[table])
    for sql in (*_INDEXES, *_TRIGGERS):
        connection.exec_driver_sql(sql)


def validate(connection: Connection) -> bool:
    """Check exact v11 table definitions and their named indexes and triggers."""
    expected = {**_TABLES, **{sql.split(" INDEX ", 1)[1].split()[0]: sql for sql in _INDEXES},
                **{sql.split()[2]: sql for sql in _TRIGGERS}}
    existing = dict(connection.exec_driver_sql(
        "SELECT name, sql FROM sqlite_schema WHERE sql IS NOT NULL",
    ).all())
    return all(" ".join(existing.get(name, "").split()) == " ".join(sql.split()) for name, sql in expected.items())
