"""Frozen DDL for the V1.0 core entities, independent of the live ORM."""

from sqlalchemy.engine import Connection


DEFAULT_GOAL_START = "date('now', '+8 hours')"
SYSTEM_CATEGORIES = (
    ("health", "健康"), ("study", "学习"), ("work", "工作"),
    ("life", "生活"), ("finance", "财务"), ("creation", "创作"),
)
SYSTEM_KEYS = ", ".join(f"'{key}'" for key, _ in SYSTEM_CATEGORIES)
_OWNER = "user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT"
_IDENTITY = f"id TEXT NOT NULL PRIMARY KEY, {_OWNER}"
_RECOVERY = """deleted_at INTEGER,
    revision INTEGER NOT NULL DEFAULT 1"""
RECOVERY_CHECKS = (
    "deleted_at IS NULL OR typeof(deleted_at) = 'integer'",
    "typeof(revision) = 'integer' AND revision >= 1",
)
_STATE = """life TEXT NOT NULL DEFAULT 'not_started',
    confirmation TEXT NOT NULL DEFAULT 'active',
    completed_at INTEGER,
    remind_on TEXT"""
_WHITESPACE = "char(9,10,11,12,13,28,29,30,31,32,133,160,5760,8192,8193,8194,8195,8196,8197,8198,8199,8200,8201,8202,8232,8233,8239,8287,12288)"
_NAME = f"name = trim(name, {_WHITESPACE}) AND length(name) BETWEEN 1 AND 40 AND instr(name, char(0)) = 0"
_DESCRIPTION = "description IS NULL OR (length(description) <= 60 AND instr(description, char(0)) = 0)"
_COMPLETED_AT = "completed_at IS NULL OR typeof(completed_at) = 'integer'"


def _day(column: str, *, optional: bool = False) -> str:
    valid = (
        f"{column} GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' "
        f"AND substr({column}, 1, 4) <> '0000' "
        f"AND date({column}, '+0 days') IS NOT NULL AND date({column}, '+0 days') = {column}"
    )
    return f"{column} IS NULL OR ({valid})" if optional else valid


_STATE_CHECKS = (
    "life IN ('not_started', 'in_progress', 'on_hold', 'archived')",
    "confirmation IN ('active', 'pending', 'completed')",
    "(confirmation = 'completed') = (completed_at IS NOT NULL)",
    _COMPLETED_AT,
    _day("remind_on", optional=True),
)
_START_END_CHECKS = (
    _day("start_date"), _day("end_date", optional=True), "end_date IS NULL OR end_date >= start_date",
)
CORE_CHECKS = {
    "categories": (
        *RECOVERY_CHECKS, _NAME, "length(trim(name_key)) > 0 AND instr(name_key, char(0)) = 0",
        f"system_key IS NULL OR system_key IN ({SYSTEM_KEYS})",
        "archived_at IS NULL OR typeof(archived_at) = 'integer'",
    ),
    "goals": (
        *RECOVERY_CHECKS, *_STATE_CHECKS, _NAME, _DESCRIPTION,
        "time_type IN ('long', 'short', 'custom')",
        _day("start_date"), _day("target_date", optional=True), "target_date IS NULL OR target_date >= start_date",
        _day("completed_on", optional=True), "(completed_on IS NULL) = (completed_at IS NULL)",
        "completed_at IS NULL OR (date(completed_at / 1000000 - (completed_at % 1000000 < 0), "
        "'unixepoch', '+8 hours') IS completed_on)",
    ),
    "milestones": (
        *RECOVERY_CHECKS, _NAME, _DESCRIPTION, _day("expected_on", optional=True), _COMPLETED_AT,
    ),
    "project_plans": (
        *RECOVERY_CHECKS, *_STATE_CHECKS, *_START_END_CHECKS, _NAME, _DESCRIPTION,
        "kind IN ('staged', 'ongoing', 'temporary')",
    ),
    "plan_phases": (
        *RECOVERY_CHECKS, *_STATE_CHECKS, *_START_END_CHECKS, _NAME,
        "typeof(position) = 'integer' AND position >= 0",
    ),
}


def _owner_fk(column: str, parent: str) -> str:
    return f"FOREIGN KEY ({column}, user_id) REFERENCES {parent}(id, user_id) ON DELETE RESTRICT"


def _entity(table: str, columns: str, *constraints: str) -> str:
    checks = (f"CHECK ({expression})" for expression in CORE_CHECKS[table])
    definitions = ",\n    ".join((_IDENTITY, columns, _RECOVERY, "UNIQUE (id, user_id)", *constraints, *checks))
    return f"CREATE TABLE {table} (\n    {definitions}\n)"


_EDGES = {
    "goal_plans": ("goal_id", "goals"),
    "milestone_plans": ("milestone_id", "milestones"),
}
_TABLES = {
    "categories": _entity(
        "categories", "name TEXT NOT NULL, name_key TEXT NOT NULL, system_key TEXT, archived_at INTEGER",
        "UNIQUE (user_id, name_key)", "UNIQUE (user_id, system_key)",
    ),
    "goals": _entity(
        "goals", f"""name TEXT NOT NULL, description TEXT, time_type TEXT NOT NULL DEFAULT 'long',
        start_date TEXT NOT NULL DEFAULT ({DEFAULT_GOAL_START}), target_date TEXT, category_id TEXT,
        completed_on TEXT, {_STATE}""",
        _owner_fk("category_id", "categories"),
    ),
    "milestones": _entity(
        "milestones", """goal_id TEXT NOT NULL, name TEXT NOT NULL, description TEXT,
        expected_on TEXT, completed_at INTEGER""",
        _owner_fk("goal_id", "goals"),
    ),
    "project_plans": _entity(
        "project_plans", f"""name TEXT NOT NULL, description TEXT, start_date TEXT NOT NULL, end_date TEXT,
        kind TEXT NOT NULL, category_id TEXT, {_STATE}""",
        _owner_fk("category_id", "categories"),
    ),
    "plan_phases": _entity(
        "plan_phases", f"""plan_id TEXT NOT NULL, name TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT,
        position INTEGER NOT NULL, {_STATE}""",
        _owner_fk("plan_id", "project_plans"), "UNIQUE (id, plan_id, user_id)",
    ),
    **{
        table: f"""CREATE TABLE {table} (
            {column} TEXT NOT NULL, plan_id TEXT NOT NULL, {_OWNER},
            PRIMARY KEY ({column}, plan_id),
            {_owner_fk(column, parent)}, {_owner_fk("plan_id", "project_plans")}
        )"""
        for table, (column, parent) in _EDGES.items()
    },
}
CORE_TABLES = frozenset(_TABLES)

CORE_INDEXES = {
    "goals": (("user_id",), ("category_id", "user_id")),
    "milestones": (("user_id",), ("goal_id", "user_id")),
    "project_plans": (("user_id",), ("category_id", "user_id")),
    "plan_phases": (("user_id",), ("plan_id", "user_id")),
    **{table: (("user_id",), (column, "user_id"), ("plan_id", "user_id"))
       for table, (column, _) in _EDGES.items()},
}
_INDEXES = {
    f"ix_{table}_{'_'.join(columns)}":
        f"CREATE INDEX ix_{table}_{'_'.join(columns)} ON {table} ({', '.join(columns)})"
    for table, indexes in CORE_INDEXES.items() for columns in indexes
}


def _trigger(name: str, table: str, event: str, condition: str, message: str) -> str:
    return f"""CREATE TRIGGER {name} BEFORE {event} ON {table}
        WHEN {condition}
        BEGIN SELECT RAISE(ABORT, '{message}'); END"""


def _immutable(table: str, *columns: str) -> str:
    differences = " OR ".join(f"OLD.{column} IS NOT NEW.{column}" for column in columns)
    return _trigger(f"v10_{table}_identity", table, "UPDATE", differences, "immutable identity")


def _has_unavailable_parent(column: str, parent: str) -> str:
    unavailable = "deleted_at IS NOT NULL"
    if parent == "categories":
        unavailable += " OR archived_at IS NOT NULL"
    return f"""EXISTS (SELECT 1 FROM {parent}
        WHERE id = NEW.{column} AND user_id = NEW.user_id AND ({unavailable}))"""


_TRIGGER_SQL = [_immutable("users", "id")]
for _table in CORE_CHECKS:
    _parent_key = {"milestones": ("goal_id",), "plan_phases": ("plan_id",), "categories": ("system_key",)}
    _TRIGGER_SQL.append(_immutable(_table, "id", "user_id", *_parent_key.get(_table, ())))
    _TRIGGER_SQL.append(_trigger(
        f"v10_{_table}_retention", _table, "DELETE",
        "OLD.deleted_at IS NULL OR OLD.deleted_at > (CAST(strftime('%s', 'now') AS INTEGER) - 2592000) * 1000000",
        "30-day recovery period",
    ))
for _table in ("goals", "project_plans"):
    _unavailable = _has_unavailable_parent("category_id", "categories")
    _TRIGGER_SQL.extend((
        _trigger(f"v10_{_table}_category_insert", _table, "INSERT", _unavailable, "unavailable category"),
        _trigger(f"v10_{_table}_category_update", _table, "UPDATE",
                 f"OLD.category_id IS NOT NEW.category_id AND {_unavailable}", "unavailable category"),
    ))
for _table, (_column, _parent) in {
    "milestones": ("goal_id", "goals"), "plan_phases": ("plan_id", "project_plans"), **_EDGES,
}.items():
    _unavailable = _has_unavailable_parent(_column, _parent)
    if _table in _EDGES:
        _unavailable += " OR " + _has_unavailable_parent("plan_id", "project_plans")
        _TRIGGER_SQL.append(_immutable(_table, _column, "plan_id", "user_id"))
    _TRIGGER_SQL.append(_trigger(
        f"v10_{_table}_parent_insert", _table, "INSERT", _unavailable, "soft-deleted parent",
    ))

# Default categories for both existing accounts and accounts created through the legacy API.
_UUID = """lower(hex(randomblob(4)) || '-' || hex(randomblob(2)) || '-4' ||
    substr(hex(randomblob(2)), 2) || '-' || substr('89ab', (random() & 3) + 1, 1) ||
    substr(hex(randomblob(2)), 2) || '-' || hex(randomblob(6)))"""
_SEED = "INSERT INTO categories (id, user_id, name, name_key, system_key)"
_TRIGGER_SQL.append(
    "CREATE TRIGGER v10_users_default_categories AFTER INSERT ON users BEGIN\n"
    + "".join(f"    {_SEED} VALUES ({_UUID}, NEW.id, '{name}', '{name}', '{key}');\n"
              for key, name in SYSTEM_CATEGORIES)
    + "END"
)
_TRIGGERS = {sql.split()[2]: sql for sql in _TRIGGER_SQL}
_SCHEMA = {"table": _TABLES, "index": _INDEXES, "trigger": _TRIGGERS}


def upgrade(connection: Connection) -> None:
    """Add the core schema without rebuilding any of the existing tables."""
    for objects in _SCHEMA.values():
        for sql in objects.values():
            connection.exec_driver_sql(sql)
    for key, name in SYSTEM_CATEGORIES:
        connection.exec_driver_sql(f"{_SEED} SELECT {_UUID}, id, ?, ?, ? FROM users", (name, name, key))


def validate(connection: Connection, *, overrides: dict[str, str] | None = None) -> bool:
    """Verify the frozen table, index and trigger definitions."""
    for kind, objects in _SCHEMA.items():
        existing = dict(connection.exec_driver_sql(
            "SELECT name, sql FROM sqlite_schema WHERE type = ? AND sql IS NOT NULL", (kind,),
        ).all())
        if any(" ".join(existing.get(name, "").split()) != " ".join((overrides or {}).get(name, sql).split())
               for name, sql in objects.items()):
            return False
    return True
