"""Preserve existing receipts while extending history and guarded recovery."""

from sqlalchemy.engine import Connection

from app.db import habit_links_v12 as v12, recurrence_v13 as v13, task_entities_v11 as v11
from app.db.core_entities_v10 import _UUID, _day, _has_unavailable_parent, _owner_fk, _trigger


ENTITY_TABLES = {
    "goals": "goal", "milestones": "milestone", "project_plans": "project_plan", "plan_phases": "phase",
    "tasks": "task", "habits": "habit", "task_templates": "task_template",
    "daily_plan_arrangements": "arrangement", "plans": "legacy_plan",
}
_ADDED_TYPES = (
    "entity.observe", "entity.create", "entity.update", "entity.soft-delete", "entity.restore", "entity.purge",
    "relation.link", "relation.update", "relation.unlink", "habit.rule-create", "habit.rule-update",
)
_ADDED_TYPES_SQL = ",".join(f"'{kind}'" for kind in _ADDED_TYPES)
_KINDS = ",".join(f"'{kind}'" for kind in (*ENTITY_TABLES.values(), "relation"))
EVENT_CHECKS = tuple(
    f"({check} OR (subject_kind IN ({_KINDS}) AND event_type IN ({_ADDED_TYPES_SQL})))"
    if check.startswith("((subject_kind") else check[:-1] + "," + _ADDED_TYPES_SQL + ")"
    if check.startswith("event_type IN (") else check
    for check in v12.EVENT_CHECKS
)
_AUDIT = v12._AUDIT.split(",\n    CHECK", 1)[0] + "".join(
    f",\n    CHECK ({check})" for check in EVENT_CHECKS
) + "\n)"
_LEGACY_EDGE = """CREATE TABLE habit_plan_links (
    habit_id VARCHAR(36) NOT NULL, plan_id VARCHAR(36) NOT NULL, user_id INTEGER NOT NULL,
    PRIMARY KEY (habit_id, plan_id),
    FOREIGN KEY (habit_id,user_id) REFERENCES habits(id,user_id) ON DELETE RESTRICT,
    FOREIGN KEY (plan_id,user_id) REFERENCES plans(id,user_id) ON DELETE RESTRICT
)"""
_REVISIONS = v13._TABLES["task_template_revisions"].replace(
    f",\n        {_owner_fk('template_id', 'task_templates')}", "",
)
_REBUILT = {
    "audit_events": _AUDIT, "tasks": v12._TABLES["tasks"],
    "plan_tasks": v12._TABLES["plan_tasks"], "daily_plan_arrangements": v12._TABLES["daily_plan_arrangements"],
    "task_habits": v12._TABLES["task_habits"], "habit_checkin_sources": v12._TABLES["habit_checkin_sources"],
    "task_template_revisions": _REVISIONS, "task_occurrences": v13._TABLES["task_occurrences"],
    "habit_plan_links": _LEGACY_EDGE,
}
PROGRESS_CHECKS = (
    "typeof(schema_version)='integer' AND schema_version>=1",
    "typeof(formula_version)='integer' AND formula_version>=1", _day("as_of_date"),
    "typeof(captured_at)='integer'", v11._json_object("payload"),
)
_NEW = {
    f"{kind}_progress_snapshots": v11._table(
        f"{kind}_progress_snapshots", f"""{v11._IDENTITY}, {kind}_key TEXT NOT NULL, as_of_date TEXT NOT NULL,
        captured_at INTEGER NOT NULL, schema_version INTEGER NOT NULL, formula_version INTEGER NOT NULL,
        payload TEXT NOT NULL, UNIQUE(user_id,{kind}_key,as_of_date)""", PROGRESS_CHECKS,
    )
    for kind in ("goal", "plan")
}
for _target in ("task", "habit"):
    _NEW[f"goal_{_target}s"] = v11._table(
        f"goal_{_target}s", f"""goal_id TEXT NOT NULL, {_target}_id VARCHAR(36) NOT NULL, {v11._OWNER},
        PRIMARY KEY(goal_id,{_target}_id), {_owner_fk('goal_id','goals')}, {_owner_fk(f'{_target}_id',f'{_target}s')}""",
        (),
    )
_NEW["history_coverage"] = """CREATE TABLE history_coverage (
    id INTEGER PRIMARY KEY CHECK (id=1), started_at INTEGER NOT NULL CHECK (typeof(started_at)='integer')
)"""
NEW_TABLES = frozenset(_NEW)
_CLOCK_US = """(CAST(strftime('%s','now') AS INTEGER)*1000000+CAST(substr(strftime('%f','now'),4,3) AS INTEGER)*1000)"""
_DAY_SQL = "date('now','+8 hours')"
_INDEXES = (
    "CREATE INDEX ix_habit_plan_links_plan ON habit_plan_links (plan_id)",
    "CREATE INDEX ix_audit_business_history ON audit_events (user_id,business_date,recorded_at,id)",
    "CREATE INDEX ix_goal_tasks_task_history ON goal_tasks (task_id,user_id)",
    "CREATE INDEX ix_goal_habits_habit_history ON goal_habits (habit_id,user_id)",
    "CREATE UNIQUE INDEX ux_retired_occurrence_slot ON audit_events "
    "(user_id,json_extract(result_json,'$.occurrence.template_id'),json_extract(result_json,'$.occurrence.slot_key')) "
    "WHERE event_type='entity.purge' AND json_type(result_json,'$.occurrence')='object'",
)


def _json(alias: str, fields: tuple[str, ...]) -> str:
    return "json_object(" + ",".join(f"'{field}',{alias}.{field}" for field in fields) + ")"


def _observe(
    table: str, operation: str, label: str, kind: str, event: str, *,
    owner: str, subject: str, before: str = "NULL", after: str = "'{}'", when: str = "1",
) -> str:
    return f"""CREATE TRIGGER v14_{table}_{label} AFTER {operation} ON {table} WHEN {when}
    BEGIN INSERT INTO audit_events
      (id,user_id,event_type,subject_kind,subject_key,business_date,recorded_at,
       actor_kind,request_hash,result_json,before_json,after_json)
      VALUES ({_UUID},{owner},'{event}','{kind}',{subject},{_DAY_SQL},{_CLOCK_US},
              'system',lower(hex(randomblob(32))),'{{}}',{before},{after}); END"""


_WATCH = {
    "goals": ("id","name","description","time_type","start_date","target_date","category_id","life","confirmation",
              "completed_at","completed_on","remind_on","deleted_at"),
    "milestones": ("id","goal_id","name","description","expected_on","completed_at","deleted_at"),
    "project_plans": ("id","name","description","start_date","end_date","kind","category_id","life","confirmation",
                      "completed_at","remind_on","deleted_at"),
    "plan_phases": ("id","plan_id","name","start_date","end_date","position","life","confirmation",
                    "completed_at","remind_on","deleted_at"),
    "tasks": ("id","title","description","note","priority","due","scheduled_date","life","outcome","deleted_at",
              "revision","completed_at","completion_time_known"),
    "habits": ("id","name","note","created_on","deleted_at"),
    "daily_plan_arrangements": ("id","task_id","arrangement_date","time","deleted_at","revision"),
    "plans": ("id","title","plan_date","time","done","deleted_at"),
}
_RELS = {
    "plan_tasks": ("plan_id","task_id","phase_id"),
    "goal_plans": ("goal_id","plan_id"),
    "milestone_plans": ("milestone_id","plan_id"),
    "goal_tasks": ("goal_id","task_id"),
    "goal_habits": ("goal_id","habit_id"),
    "habit_plan_links": ("plan_id","habit_id"),
}
_PARENT_NAMES = {
    "plan_tasks": (("project_plans","plan_id","plan_name","name"), ("tasks","task_id","task_title","title"),
                   ("plan_phases","phase_id","phase_name","name")),
    "goal_plans": (("goals","goal_id","goal_name","name"), ("project_plans","plan_id","plan_name","name")),
    "milestone_plans": (("milestones","milestone_id","milestone_name","name"), ("project_plans","plan_id","plan_name","name")),
    "goal_tasks": (("goals","goal_id","goal_name","name"), ("tasks","task_id","task_title","title")),
    "goal_habits": (("goals","goal_id","goal_name","name"), ("habits","habit_id","habit_name","name")),
    "habit_plan_links": (("plans","plan_id","plan_title","title"), ("habits","habit_id","habit_name","name")),
}


def _relation_data(table: str, alias: str, fields: tuple[str, ...]) -> str:
    values = _json(alias, fields)
    names = ",".join(
        f"'$.{label}',(SELECT {name} FROM {parent} WHERE id={alias}.{column} AND user_id={alias}.user_id)"
        for parent, column, label, name in _PARENT_NAMES[table]
    )
    return f"json_set({values},'$.relationship','{table}',{names})"


def _observations() -> tuple[str, ...]:
    result = []
    for table, fields in _WATCH.items():
        kind = ENTITY_TABLES[table]
        old, new = _json("OLD", fields), _json("NEW", fields)
        if table == "daily_plan_arrangements":
            new = f"json_set({new},'$.task_title',(SELECT title FROM tasks WHERE id=NEW.task_id AND user_id=NEW.user_id))"
            old = f"json_set({old},'$.task_title',(SELECT title FROM tasks WHERE id=OLD.task_id AND user_id=OLD.user_id))"
        excluded = {"id","deleted_at","revision","outcome","completed_at","completion_time_known"}
        if table == "tasks":
            excluded.add("life")
        tracked = tuple(field for field in fields if field not in excluded)
        change = " OR ".join(f"OLD.{field} IS NOT NEW.{field}" for field in tracked)
        if table == "tasks":
            change += (" OR (OLD.life IS NOT NEW.life AND OLD.outcome IS NEW.outcome)"
                       " OR (NEW.outcome='pending' AND OLD.outcome IS NOT NEW.outcome)")
        elif "completed_at" in fields:
            change += " OR OLD.completed_at IS NOT NEW.completed_at"
        result.append(_observe(table,"INSERT","create",kind,"entity.create",
                               owner="NEW.user_id",subject="NEW.id",after=new))
        result.append(_observe(table,"UPDATE","edit",kind,"entity.update",
                               owner="NEW.user_id",subject="NEW.id",before=old,after=new,when=change))
    for table, fields in _RELS.items():
        new, old = _relation_data(table,"NEW",fields), _relation_data(table,"OLD",fields)
        unlink = ("EXISTS (SELECT 1 FROM plans p WHERE p.id=OLD.plan_id AND p.deleted_at IS NULL)"
                  if table == "habit_plan_links" else "1")
        result.append(_observe(table,"INSERT","link","relation","relation.link", owner="NEW.user_id",
                               subject=f"NEW.{fields[0]}",after=new))
        result.append(_observe(table,"DELETE","unlink","relation","relation.unlink",owner="OLD.user_id",
                               subject=f"OLD.{fields[0]}",before=old,when=unlink))
        if "phase_id" in fields:
            result.append(_observe(table,"UPDATE","move","relation","relation.update",owner="NEW.user_id",
                                   subject=f"NEW.{fields[0]}",before=old,after=new,when="OLD.phase_id IS NOT NEW.phase_id"))
    rule = ("habit_id","effective_from","status","name","note","frequency_kind","weekly_target")
    for operation in ("INSERT","UPDATE"):
        name = "create" if operation == "INSERT" else "update"
        old, new = _json("OLD",rule), _json("NEW",rule)
        result.append(_observe("habit_rule_versions",operation,name,"habit",f"habit.rule-{name}",
                               owner="(SELECT user_id FROM habits WHERE id=NEW.habit_id)",subject="NEW.habit_id",
                               before=old if operation == "UPDATE" else "NULL",after=new,
                               when=f"{old} IS NOT {new}" if operation == "UPDATE" else "1"))
    return tuple(result)


def _purge_guard(table: str, kind: str) -> str:
    return _trigger(f"v14_{table}_purge",table,"DELETE",f"""NOT EXISTS (
        SELECT 1 FROM audit_events e WHERE e.user_id=OLD.user_id AND e.subject_kind='{kind}' AND e.subject_key=OLD.id
        AND e.event_type='entity.purge' AND json_extract(e.before_json,'$.deleted_at') IS OLD.deleted_at
        AND e.recorded_at >= OLD.deleted_at + 2592000000000
    )""","explicit purge receipt required")


_TRIGGERS = (
    *(_trigger(f"v14_{table}_{operation.lower()}",table,operation,"1","immutable history snapshot")
      for table in ("history_snapshots","goal_progress_snapshots","plan_progress_snapshots","history_coverage")
      for operation in ("UPDATE","DELETE")),
    _trigger("v14_daily_snapshot_validate","history_snapshots","INSERT",
             "NEW.schema_version NOT IN (1,2,3) OR NOT (" + v11._json_object("NEW.payload") + ")",
             "invalid history snapshot"),
    _trigger("v14_user_snapshot_guard","users","DELETE",
             "EXISTS (SELECT 1 FROM history_snapshots WHERE user_id=OLD.id)","account has frozen snapshots"),
    _trigger("v14_legacy_edge_active","habit_plan_links","INSERT",
             _has_unavailable_parent("plan_id","plans") + " OR " + _has_unavailable_parent("habit_id","habits"),
             "soft-deleted relationship endpoint"),
    _trigger("v14_legacy_plan_retention","plans","DELETE",v11._RETENTION,"30-day recovery period"),
    v11._identity_trigger("plans","id","user_id","plan_date").replace("v11_", "v14_"),
    *(_trigger(f"v14_goal_{kind}s_active",f"goal_{kind}s","INSERT",
               _has_unavailable_parent("goal_id","goals") + " OR " + _has_unavailable_parent(f"{kind}_id",f"{kind}s"),
               "soft-deleted relationship endpoint") for kind in ("task","habit")),
    *(_purge_guard(table,kind) for table,kind in ENTITY_TABLES.items()),
    _trigger("v14_habit_goal_trash_guard","habits","UPDATE",
             "OLD.deleted_at IS NULL AND NEW.deleted_at IS NOT NULL AND EXISTS ("
             "SELECT 1 FROM goal_habits WHERE habit_id=OLD.id AND user_id=OLD.user_id)","Habit has Goal references"),
    _trigger("v14_habit_rule_purge_guard","habits","DELETE",
             "EXISTS (SELECT 1 FROM habit_rule_versions WHERE habit_id=OLD.id)","Habit has rule history"),
    _trigger("v14_task_source_purge_guard","tasks","DELETE",
             "EXISTS (SELECT 1 FROM habit_checkin_sources WHERE user_id=OLD.user_id "
             "AND source_event_id=OLD.current_completion_id AND released_by IS NULL)","Task has reversible Habit sources"),
    _trigger("v14_occurrence_retire","task_occurrences","DELETE", """NOT EXISTS (
        SELECT 1 FROM audit_events e WHERE e.event_type='entity.purge' AND e.subject_kind='task'
        AND e.user_id=OLD.user_id AND e.subject_key=OLD.task_id
        AND json_extract(e.result_json,'$.occurrence.template_id') IS OLD.template_id
        AND json_extract(e.result_json,'$.occurrence.slot_key') IS OLD.slot_key)""","occurrence retirement receipt required"),
    _trigger("v14_occurrence_retired_slot","task_occurrences","INSERT", """EXISTS (
        SELECT 1 FROM audit_events e WHERE e.event_type='entity.purge' AND e.user_id=NEW.user_id
        AND json_extract(e.result_json,'$.occurrence.template_id')=NEW.template_id
        AND (json_extract(e.result_json,'$.occurrence.slot_key')=NEW.slot_key OR (
              json_extract(e.result_json,'$.occurrence.frequency')<>json_extract(NEW.rule_snapshot,'$.frequency')
          AND json_extract(e.result_json,'$.occurrence.period_start')<=json_extract(NEW.rule_snapshot,'$.period_end')
          AND json_extract(e.result_json,'$.occurrence.period_end')>=json_extract(NEW.rule_snapshot,'$.period_start'))))""",
             "retired period cannot be reused"),
    *_observations(),
)
_OLD_AUDIT_LIVE = next(sql for sql in v12._TRIGGERS if " v11_audit_live_task " in sql)
_AUDIT_LIVE = _OLD_AUDIT_LIVE.replace(
    "NEW.subject_kind = 'task' AND NEW.event_type <> 'migration.baseline'",
    f"NEW.subject_kind = 'task' AND NEW.event_type IN ({v11._EVENT_TYPES})",
)
_V12_TRIGGERS = tuple(_AUDIT_LIVE if sql == _OLD_AUDIT_LIVE else sql for sql in v12._TRIGGERS)
_V13_TRIGGERS = tuple(sql for sql in v13._TRIGGERS if " v13_occurrence_delete " not in sql)
_V12_INDEXES = tuple(
    sql.replace("WHERE subject_kind = 'task'", f"WHERE subject_kind='task' AND event_type IN ({v11._EVENT_TYPES},'migration.baseline')")
    if " ux_audit_task_transition " in sql else sql for sql in v12._INDEXES
)


def upgrade(connection: Connection) -> None:
    rebuilt = set(_REBUILT)
    # Some triggers on live tables also reference rebuilt tables; reinstall them from frozen SQL.
    for sql in (*v12._TRIGGERS,*v13._TRIGGERS):
        connection.exec_driver_sql(f"DROP TRIGGER {sql.split()[2]}")
    for sql in (*v12._INDEXES,*v13._INDEXES):
        name, _, tail = sql.split(" INDEX ",1)[1].partition(" ON ")
        if tail.split()[0] in rebuilt:
            connection.exec_driver_sql(f"DROP INDEX {name}")
    connection.exec_driver_sql("DROP INDEX ix_habit_plan_links_plan")
    for table in reversed(_REBUILT):
        connection.exec_driver_sql(f"ALTER TABLE {table} RENAME TO {table}_v13")
    connection.exec_driver_sql("ALTER TABLE plans ADD COLUMN deleted_at INTEGER CHECK (deleted_at IS NULL OR typeof(deleted_at)='integer')")
    for table in ("plans","habits"):
        connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN revision INTEGER NOT NULL DEFAULT 1 CHECK (typeof(revision)='integer' AND revision>=1)")
    for sql in (*_REBUILT.values(),*_NEW.values()):
        connection.exec_driver_sql(sql)
    for table in _REBUILT:
        connection.exec_driver_sql(f"INSERT INTO {table} SELECT * FROM {table}_v13")
    connection.exec_driver_sql(f"INSERT INTO history_coverage VALUES (1,{_CLOCK_US})")
    # Record observed state at upgrade time. Never assign a past effective date to it.
    for table in ("tasks","daily_plan_arrangements","project_plans","plan_phases"):
        connection.exec_driver_sql(f"""INSERT INTO audit_events
            (id,user_id,event_type,subject_kind,subject_key,business_date,recorded_at,
             actor_kind,request_hash,result_json,after_json)
            SELECT {_UUID},t.user_id,'entity.observe','{ENTITY_TABLES[table]}',t.id,{_DAY_SQL},
                   c.started_at,'system',lower(hex(randomblob(32))),'{{}}',{_json('t',_WATCH[table])}
            FROM {table} t CROSS JOIN history_coverage c""")
    connection.exec_driver_sql(f"""INSERT INTO audit_events
        (id,user_id,event_type,subject_kind,subject_key,business_date,recorded_at,
         actor_kind,request_hash,result_json,after_json)
        SELECT {_UUID},t.user_id,'entity.observe','relation',t.plan_id,{_DAY_SQL},c.started_at,
               'system',lower(hex(randomblob(32))),'{{}}',{_relation_data('plan_tasks','t',_RELS['plan_tasks'])}
        FROM plan_tasks t CROSS JOIN history_coverage c""")
    for table in reversed(tuple(_REBUILT)[1:]):
        connection.exec_driver_sql(f"DROP TABLE {table}_v13")
    connection.exec_driver_sql("DELETE FROM audit_events_v13 WHERE related_event_id IS NOT NULL")
    connection.exec_driver_sql("DROP TABLE audit_events_v13")
    for sql in (*_V12_INDEXES,*v13._INDEXES):
        if sql.split(" ON ",1)[1].split()[0] in rebuilt:
            connection.exec_driver_sql(sql)
    for sql in (*_INDEXES,*_V12_TRIGGERS,*_V13_TRIGGERS,*_TRIGGERS):
        connection.exec_driver_sql(sql)


def validate(connection: Connection, *, audit_column: str | None = None,
             overrides: dict[str, str] | None = None,
             table_overrides: dict[str, str] | None = None) -> bool:
    tables = {**v12._TABLES,**v13._TABLES,**_REBUILT,**_NEW}
    # Later versions may append columns to a frozen table (v18 check-ins);
    # only the named tables are replaced, everything else stays exact.
    tables.update({name: sql for name, sql in (table_overrides or {}).items() if name in tables})
    if audit_column is not None:
        # SQLite appends the column immediately before the first table constraint.
        table = tables["audit_events"]
        before, separator, after = table.partition(", UNIQUE (id, user_id)")
        tables["audit_events"] = before + ", " + audit_column + separator + after
    indexes = {sql.split(" INDEX ",1)[1].split()[0]:sql for sql in (*_V12_INDEXES,*v13._INDEXES,*_INDEXES)}
    triggers = {sql.split()[2]:sql for sql in (*_V12_TRIGGERS,*_V13_TRIGGERS,*_TRIGGERS)}
    triggers.update({name: sql for name, sql in (overrides or {}).items() if name in triggers})
    actual = dict(connection.exec_driver_sql("SELECT name,sql FROM sqlite_schema WHERE sql IS NOT NULL").all())
    return all(" ".join(actual.get(name,"").split())==" ".join(sql.split())
               for name,sql in {**tables,**indexes,**triggers}.items())
