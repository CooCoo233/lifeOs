"""Versioned replacement of the v16 import metadata constraints."""

from sqlalchemy.engine import Connection

from app.db import core_entities_v10, history_v14, portability_v16 as v16
from app.db.core_entities_v10 import _trigger


DEFERRED = " DEFERRABLE INITIALLY DEFERRED"
AUDIT_COLUMN = v16.AUDIT_COLUMN + DEFERRED
BATCHES, KEYS = v16._TABLES
BATCHES = BATCHES.replace("format_version=1", "format_version IN (1,2,3)")
KEYS = KEYS.replace("ON DELETE RESTRICT,", f"ON DELETE RESTRICT{DEFERRED},")
_TABLES = (BATCHES, KEYS)


def pending(owner: str, batch: str) -> str:
    return f"""EXISTS (
        SELECT 1 FROM data_import_keys m
        WHERE m.import_id={batch} AND m.user_id={owner}
          AND m.namespace='load' AND m.kind='batch'
          AND m.source_key='self' AND m.target_key=m.import_id
          AND NOT EXISTS (SELECT 1 FROM data_import_batches b WHERE b.id=m.import_id)
    )"""


def mapped(owner: str, kind: str, target: str, batch: str = "k.import_id") -> str:
    return f"""EXISTS (
        SELECT 1 FROM data_import_keys k
        WHERE k.user_id={owner} AND k.kind='{kind}' AND k.target_key={target}
          AND k.import_id={batch} AND k.namespace IN ('v1','v2','v3')
          AND {pending(owner, 'k.import_id')}
    )"""


_EDGE_FIELDS = history_v14._RELS | {
    "plan_habits": ("plan_id", "habit_id"),
    "task_habits": ("task_id", "habit_id"),
    "habit_checkins": ("habit_id", "checkin_date"),
    "habit_rule_versions": ("habit_id", "effective_from"),
    "habit_checkin_sources": ("source_event_id", "habit_id", "checkin_date"),
    "habit_plan_links": ("habit_id", "plan_id"),
}


def _row_match(table: str) -> str:
    alias = "NEW"
    owner = f"{alias}.user_id"
    if table == "habit_rule_versions":
        owner = "(SELECT user_id FROM habits WHERE id=NEW.habit_id)"
    if table in _EDGE_FIELDS:
        fields = _EDGE_FIELDS[table]
        if table in history_v14._RELS:
            fields = tuple(field for field in fields if field != "phase_id")
        target = "json_array(" + ",".join(f"NEW.{field}" for field in fields) + ")"
        return mapped(owner, table, target)
    kind = history_v14.ENTITY_TABLES[table]
    return mapped(owner, kind, "NEW.id")


_INSERT_EXCEPTIONS = {
    "v10_goals_category_insert", "v10_project_plans_category_insert",
    "v10_milestones_parent_insert", "v10_plan_phases_parent_insert",
    "v10_goal_plans_parent_insert", "v10_milestone_plans_parent_insert",
    "v11_tasks_category_insert", "v11_tasks_initial_outcome",
    "v11_plan_tasks_parent_insert", "v11_arrangements_parent_insert",
    "v12_plan_habits_parent", "v12_task_habits_parent", "v12_source_insert",
    "v14_legacy_edge_active", "v14_goal_tasks_active", "v14_goal_habits_active",
}


def _overrides() -> dict[str, str]:
    result = {}
    raw = (*core_entities_v10._TRIGGER_SQL, *history_v14._V12_TRIGGERS, *history_v14._TRIGGERS)
    for sql in raw:
        name = sql.split()[2]
        head, separator, tail = sql.partition(" WHEN ")
        if not separator:
            head, separator, tail = sql.partition("\n        WHEN ")
        if name in ("v11_audit_live_task", "v11_audit_no_new_baseline"):
            match = mapped("NEW.user_id", "audit_event", "NEW.id", "NEW.import_id")
        elif name in _INSERT_EXCEPTIONS or (
            head.startswith("CREATE TRIGGER v14_") and " AFTER INSERT " in head
        ):
            table = head.split(" ON ")[1].split()[0]
            match = _row_match(table)
        elif name.endswith("_purge") or name == "v14_occurrence_retire":
            result[name] = sql.replace("WHERE e.", "WHERE e.import_id IS NULL AND e.", 1)
            continue
        else:
            continue
        result[name] = f"{head}{separator}NOT ({match}) AND ({tail.split('BEGIN', 1)[0].strip()})\nBEGIN{tail.split('BEGIN', 1)[1]}"
    return result


OVERRIDES = _overrides()
CHECKIN_RULE = """CREATE TRIGGER habit_checkins_active_rule BEFORE INSERT ON habit_checkins
    WHEN (SELECT status FROM habit_rule_versions WHERE habit_id=NEW.habit_id
        AND effective_from<=NEW.checkin_date ORDER BY effective_from DESC LIMIT 1) IS NOT 'active'
      AND NOT (""" + _row_match("habit_checkins") + """ AND EXISTS (
        SELECT 1 FROM audit_events e
        WHERE e.user_id=NEW.user_id AND e.subject_kind='habit' AND e.subject_key=NEW.habit_id
          AND e.business_date=NEW.checkin_date AND e.event_type='migration.baseline'
          AND """ + pending("NEW.user_id", "e.import_id") + """
      ))
    BEGIN SELECT RAISE(ABORT, 'habit check-in requires an active rule'); END"""


_TRIGGERS = tuple(
    sql for sql in v16._TRIGGERS if " v16_audit_import_owner " not in sql
) + (
    _trigger("v17_audit_import_owner", "audit_events", "INSERT",
             f"""NEW.import_id IS NOT NULL
             AND NOT EXISTS (SELECT 1 FROM data_import_batches b WHERE b.id=NEW.import_id AND b.user_id=NEW.user_id)
             AND NOT ({pending('NEW.user_id', 'NEW.import_id')} AND EXISTS (
                SELECT 1 FROM data_import_keys k WHERE k.import_id=NEW.import_id AND k.user_id=NEW.user_id
                  AND k.kind='audit_event' AND k.namespace IN ('v1','v2','v3') AND k.target_key=NEW.id
             ))""", "import audit owner mismatch"),
    _trigger("v17_import_batch_seal", "data_import_batches", "INSERT", f"""
        EXISTS (SELECT 1 FROM audit_events e WHERE e.import_id=NEW.id AND e.user_id<>NEW.user_id)
        OR EXISTS (SELECT 1 FROM data_import_keys k WHERE k.import_id=NEW.id
            AND (k.user_id<>NEW.user_id OR k.protected_until < NEW.committed_at + {v16.RETENTION_US}))
    """, "invalid import batch"),
    *(_trigger(f"v17_import_{kind}_retention_revision", "data_import_batches", "INSERT",
               f"""EXISTS (
                   SELECT 1 FROM data_import_keys k
                   WHERE k.import_id=NEW.id AND k.kind='{kind}' AND k.namespace='retention'
                     AND NOT EXISTS (SELECT 1 FROM {table} item
                         WHERE item.id=k.target_key AND item.user_id=NEW.user_id
                           AND item.revision=k.protected_revision AND item.deleted_at IS NOT NULL
                           AND k.protected_until>=item.deleted_at+{v16.RETENTION_US})
               )""", "invalid protected deletion revision") for table, kind in v16._KINDS.items()),
    _trigger("v17_import_marker_closed", "data_import_keys", "INSERT", """
        NEW.namespace='load' AND EXISTS (SELECT 1 FROM data_import_batches b WHERE b.id=NEW.import_id)
    """, "import batch already sealed"),
    _trigger("v17_import_batch_replace", "data_import_batches", "INSERT", """
        EXISTS (SELECT 1 FROM data_import_batches b WHERE b.id=NEW.id OR (
            b.user_id=NEW.user_id AND (b.operation_id=NEW.operation_id
            OR (b.format_version=NEW.format_version AND b.data_sha256=NEW.data_sha256))))
    """, "immutable import batch"),
    _trigger("v17_import_key_replace", "data_import_keys", "INSERT", """
        EXISTS (SELECT 1 FROM data_import_keys k WHERE k.import_id=NEW.import_id
            AND k.namespace=NEW.namespace AND k.kind=NEW.kind AND k.source_key=NEW.source_key)
    """, "immutable import identity"),
)


def upgrade(connection: Connection) -> None:
    if connection.dialect.server_version_info < (3, 35, 0):
        raise RuntimeError("SQLite 3.35+ is required for migration 17")
    for table in ("data_import_batches", "data_import_keys"):
        connection.exec_driver_sql(f"CREATE TEMP TABLE backup_{table} AS SELECT * FROM {table}")
    connection.exec_driver_sql("""CREATE TEMP TABLE backup_import_marks AS
        SELECT rowid AS row_order,id,user_id,import_id FROM audit_events WHERE import_id IS NOT NULL""")
    audit_guard = connection.exec_driver_sql(
        "SELECT sql FROM sqlite_schema WHERE name='v11_audit_update'",
    ).scalar_one()
    for sql in (*v16._TRIGGERS, *v16._INDEXES):
        kind, name = sql.split()[1:3]
        connection.exec_driver_sql(f"DROP {kind} {name}")
    connection.exec_driver_sql("DROP TRIGGER v11_audit_update")
    connection.exec_driver_sql("ALTER TABLE audit_events DROP COLUMN import_id")
    connection.exec_driver_sql("DROP TABLE data_import_keys")
    connection.exec_driver_sql("DROP TABLE data_import_batches")
    for sql in _TABLES:
        connection.exec_driver_sql(sql)
    for table in ("data_import_batches", "data_import_keys"):
        connection.exec_driver_sql(f"INSERT INTO {table} SELECT * FROM backup_{table}")
    connection.exec_driver_sql(f"ALTER TABLE audit_events ADD COLUMN {AUDIT_COLUMN}")
    connection.exec_driver_sql("""UPDATE audit_events SET import_id=m.import_id
        FROM backup_import_marks m
        WHERE audit_events.rowid=m.row_order AND audit_events.id=m.id AND audit_events.user_id=m.user_id""")
    if connection.exec_driver_sql("""SELECT row_order,id,user_id,import_id FROM backup_import_marks
        EXCEPT SELECT rowid,id,user_id,import_id FROM audit_events WHERE import_id IS NOT NULL""").first():
        raise RuntimeError("Audit import marks changed during migration")
    for table in ("data_import_batches", "data_import_keys"):
        connection.exec_driver_sql(f"DROP TABLE temp.backup_{table}")
    connection.exec_driver_sql("DROP TABLE temp.backup_import_marks")
    for name in OVERRIDES:
        connection.exec_driver_sql(f"DROP TRIGGER {name}")
    connection.exec_driver_sql("DROP TRIGGER habit_checkins_active_rule")
    for sql in (audit_guard, *v16._INDEXES, *_TRIGGERS, *OVERRIDES.values(), CHECKIN_RULE):
        connection.exec_driver_sql(sql)


def validate(connection: Connection) -> bool:
    actual = dict(connection.exec_driver_sql("SELECT name,sql FROM sqlite_schema WHERE sql IS NOT NULL").all())
    return all(" ".join(actual.get(sql.split()[2], "").split()) == " ".join(sql.split())
               for sql in (*_TABLES, *v16._INDEXES, *_TRIGGERS, *OVERRIDES.values(), CHECKIN_RULE))
