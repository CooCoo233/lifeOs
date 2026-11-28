"""Frozen DDL for recurring templates, their revisions and execution slots."""

from sqlalchemy.engine import Connection

from app.db.core_entities_v10 import RECOVERY_CHECKS, _day, _owner_fk, _trigger
from app.db.task_entities_v11 import TASK_CHECKS, _IDENTITY, _OWNER, _RETENTION, _json_object, _table


TEMPLATE_CHECKS = (
    *RECOVERY_CHECKS, *TASK_CHECKS[2:6],
    "frequency IN ('daily','weekly','monthly','yearly')",
    "state IN ('active','paused','archived')", _day("anchor_date"), _day("end_date", optional=True),
    "end_date IS NULL OR end_date >= anchor_date",
)
REVISION_CHECKS = (
    "typeof(revision)='integer' AND revision>=1", _day("effective_on"),
    "event IN ('create','edit','pause','resume','archive','delete','restore')",
    "typeof(recorded_at)='integer'", _json_object("snapshot"),
)
OCCURRENCE_CHECKS = (
    "typeof(template_revision)='integer' AND template_revision>=1",
    "instance_overridden IN (0,1)", _json_object("rule_snapshot"),
    """CASE WHEN json_valid(rule_snapshot) THEN
        json_type(rule_snapshot,'$.slot_key') IS 'text'
        AND slot_key IS json_extract(rule_snapshot,'$.slot_key')
        AND json_type(rule_snapshot,'$.period_start') IS 'text'
        AND json_type(rule_snapshot,'$.period_end') IS 'text'
        AND json_type(rule_snapshot,'$.slot_date') IS 'text'
        AND json_extract(rule_snapshot,'$.slot_date') BETWEEN json_extract(rule_snapshot,'$.period_start')
            AND json_extract(rule_snapshot,'$.period_end')
        ELSE 0 END""",
    """slot_key GLOB 'daily:[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
       OR slot_key GLOB 'weekly:[0-9][0-9][0-9][0-9]-W[0-9][0-9]'
       OR slot_key GLOB 'monthly:[0-9][0-9][0-9][0-9]-[0-9][0-9]'
       OR slot_key GLOB 'yearly:[0-9][0-9][0-9][0-9]'""",
)
_TABLES = {
    "task_templates": _table("task_templates", f"""{_IDENTITY}, title TEXT NOT NULL,
        description TEXT, note TEXT, priority TEXT NOT NULL DEFAULT 'medium', frequency TEXT NOT NULL,
        anchor_date TEXT NOT NULL, end_date TEXT, state TEXT NOT NULL DEFAULT 'active',
        revision INTEGER NOT NULL DEFAULT 1, deleted_at INTEGER, UNIQUE (id,user_id)""", TEMPLATE_CHECKS),
    "task_template_revisions": _table("task_template_revisions", f"""template_id TEXT NOT NULL, {_OWNER},
        revision INTEGER NOT NULL, effective_on TEXT NOT NULL, event TEXT NOT NULL, recorded_at INTEGER NOT NULL,
        snapshot TEXT NOT NULL, PRIMARY KEY (template_id,revision), UNIQUE (template_id,revision,user_id),
        {_owner_fk("template_id", "task_templates")}""", REVISION_CHECKS),
    "task_occurrences": _table("task_occurrences", f"""task_id VARCHAR(36) NOT NULL PRIMARY KEY, {_OWNER},
        template_id TEXT NOT NULL, slot_key TEXT NOT NULL, template_revision INTEGER NOT NULL,
        rule_snapshot TEXT NOT NULL, instance_overridden INTEGER NOT NULL DEFAULT 0, UNIQUE (template_id, slot_key),
        {_owner_fk("task_id", "tasks")}, {_owner_fk("template_id", "task_templates")},
        FOREIGN KEY (template_id,template_revision,user_id)
            REFERENCES task_template_revisions(template_id,revision,user_id) ON DELETE RESTRICT""", OCCURRENCE_CHECKS),
}
TABLES = frozenset(_TABLES)
_INDEXES = (
    "CREATE INDEX ix_task_templates_user ON task_templates (user_id,state)",
    "CREATE INDEX ix_task_template_revisions_user ON task_template_revisions (user_id)",
    "CREATE INDEX ix_task_occurrences_user ON task_occurrences (user_id,template_id)",
    "CREATE INDEX ix_task_occurrences_revision ON task_occurrences (template_id,template_revision,user_id)",
)
_TRIGGERS = (
    _trigger("v13_template_identity", "task_templates", "UPDATE",
             "OLD.id IS NOT NEW.id OR OLD.user_id IS NOT NEW.user_id OR NEW.revision <= OLD.revision",
             "invalid template revision or identity"),
    _trigger("v13_template_retention", "task_templates", "DELETE", _RETENTION, "30-day recovery period"),
    _trigger("v13_revision_update", "task_template_revisions", "UPDATE", "1", "immutable template revision"),
    _trigger("v13_revision_delete", "task_template_revisions", "DELETE", "1", "immutable template revision"),
    _trigger("v13_occurrence_identity", "task_occurrences", "UPDATE", """OLD.task_id IS NOT NEW.task_id
        OR OLD.user_id IS NOT NEW.user_id OR OLD.template_id IS NOT NEW.template_id OR OLD.slot_key IS NOT NEW.slot_key
        OR NEW.template_revision < OLD.template_revision OR NEW.instance_overridden < OLD.instance_overridden
        OR json_extract(OLD.rule_snapshot,'$.period_start') IS NOT json_extract(NEW.rule_snapshot,'$.period_start')
        OR json_extract(OLD.rule_snapshot,'$.period_end') IS NOT json_extract(NEW.rule_snapshot,'$.period_end')""",
             "immutable occurrence slot"),
    _trigger("v13_occurrence_delete", "task_occurrences", "DELETE", "1", "occurrence slot is retained"),
    _trigger("v13_occurrence_sync_guard", "task_occurrences", "UPDATE", """(
        OLD.rule_snapshot IS NOT NEW.rule_snapshot OR OLD.template_revision IS NOT NEW.template_revision)
        AND (NEW.template_revision <= OLD.template_revision OR OLD.instance_overridden=1
            OR NOT EXISTS (SELECT 1 FROM tasks t WHERE t.id=OLD.task_id AND t.user_id=OLD.user_id
                           AND t.life='not_started' AND t.outcome='open' AND t.deleted_at IS NULL)
            OR EXISTS (SELECT 1 FROM audit_events e WHERE e.user_id=OLD.user_id AND e.subject_kind='task'
                       AND e.subject_key=OLD.task_id AND e.event_type='task.complete'))""",
             "protected occurrence snapshot"),
    _trigger("v13_occurrence_overlap", "task_occurrences", "INSERT", """EXISTS (
        SELECT 1 FROM task_occurrences o WHERE o.template_id=NEW.template_id AND o.user_id=NEW.user_id
        AND substr(o.slot_key,1,instr(o.slot_key,':')) <> substr(NEW.slot_key,1,instr(NEW.slot_key,':'))
        AND json_extract(o.rule_snapshot,'$.period_start') <= json_extract(NEW.rule_snapshot,'$.period_end')
        AND json_extract(o.rule_snapshot,'$.period_end') >= json_extract(NEW.rule_snapshot,'$.period_start'))""",
             "overlapping occurrence periods"),
)


def upgrade(connection: Connection) -> None:
    """Add recurring tables without classifying or rewriting existing tasks."""
    for sql in (*_TABLES.values(), *_INDEXES, *_TRIGGERS):
        connection.exec_driver_sql(sql)


def validate(connection: Connection) -> bool:
    expected = {**_TABLES, **{sql.split()[2]: sql for sql in (*_INDEXES, *_TRIGGERS)}}
    actual = dict(connection.exec_driver_sql("SELECT name,sql FROM sqlite_schema WHERE sql IS NOT NULL").all())
    return all(" ".join(actual.get(name, "").split()) == " ".join(sql.split()) for name, sql in expected.items())
