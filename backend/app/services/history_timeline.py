"""Read the existing audit stream and template milestones without live source joins."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from binascii import Error as Base64Error
from datetime import date, timedelta
from json import dumps, loads

from fastapi import HTTPException
from sqlalchemy import and_, func, literal, literal_column, or_, select, text, union_all
from sqlalchemy.orm import Session

from app.db.task_entities_v11 import EPOCH
from app.models import AuditEvent, TaskTemplateRevision


def _encode(recorded_at: int, key: str) -> str:
    return urlsafe_b64encode(dumps([recorded_at,key],separators=(",",":")).encode()).decode().rstrip("=")


def _decode(cursor: str) -> tuple[int,str]:
    try:
        value = loads(urlsafe_b64decode(cursor + "="*((-len(cursor))%4)))
        if (not isinstance(value,list) or len(value)!=2 or type(value[0]) is not int
                or not -(2**63)<=value[0]<2**63
                or not isinstance(value[1],str) or not value[1]):
            raise ValueError
        return value[0],value[1]
    except (ValueError,TypeError,Base64Error,UnicodeError):
        raise HTTPException(422,"历史游标无效") from None


def _mirrors_command(table):
    """Match the preceding receipt to the SQLite observation of the same transition."""
    observed = table.c
    prior = table.alias("prior_event")
    command = table.alias("command_event")
    prior_rowid = literal_column("prior_event.rowid")
    preceding = select(prior.c.id).where(
        prior.c.user_id == observed.user_id,
        prior.c.subject_kind == observed.subject_kind,
        prior.c.subject_key == observed.subject_key,
        prior_rowid < literal_column("audit_events.rowid"),
    ).order_by(prior_rowid.desc()).limit(1).correlate(table).scalar_subquery()

    def agrees(observed_json, command_json):
        fields = func.json_each(observed_json).table_valued("key", "value")
        expected = func.json_each(command_json).table_valued("key", "value")
        matching = select(1).select_from(expected).where(
            expected.c.key == fields.c.key, expected.c.value.is_(fields.c.value),
        ).correlate(table, command, fields).exists()
        return ~select(1).select_from(fields).where(~matching).correlate(table, command).exists()

    return select(1).select_from(command).where(
        command.c.id == preceding,
        command.c.event_type == "entity.update",
        func.json_type(command.c.after_json, "$.action") == "text",
        func.json_extract(command.c.result_json, "$.event_id") == command.c.id,
        agrees(observed.before_json, command.c.before_json),
        agrees(observed.after_json, command.c.after_json),
    ).correlate(table).exists()


def read_events(
    db: Session, user_id: int, start: date, end: date, subject_kind: str | None, event_type: str | None,
    cursor: str | None, limit: int,
) -> dict:
    if start > end:
        raise HTTPException(422,"开始日期不能晚于结束日期")
    audit_table = AuditEvent.__table__
    audit = audit_table.c
    template = TaskTemplateRevision.__table__.c
    has_imports = db.scalar(text("PRAGMA user_version")) >= 16
    external = literal_column("audit_events.import_id").is_not(None) if has_imports else literal(False)
    external_template = literal_column("""EXISTS (
        SELECT 1 FROM data_import_keys k
        WHERE k.user_id=task_template_revisions.user_id AND k.kind='task_template_revisions'
          AND k.target_key=json_array(task_template_revisions.template_id,task_template_revisions.revision)
    )""") if has_imports else literal(False)
    observation = and_(audit.actor_kind == "system", audit.result_json == "{}")
    redundant = and_(observation, audit.event_type == "entity.update", _mirrors_command(audit_table))
    # Recent restores preserve both the template boundary and an operation receipt.
    # Older restores may have only the boundary.
    restored_by_command = select(1).where(
        audit.user_id == template.user_id, audit.subject_kind == "task_template",
        audit.subject_key == template.template_id, audit.event_type == "entity.restore",
        audit.recorded_at == template.recorded_at,
        func.json_extract(audit.result_json, "$.revision") == template.revision,
    ).correlate(TaskTemplateRevision.__table__).exists()
    events = union_all(
        select(audit.id.label("event_id"), audit.subject_kind, audit.subject_key, audit.event_type,
               audit.business_date, audit.recorded_at,audit.actor_kind,audit.before_json,audit.after_json,
               audit.result_json,audit.related_event_id, observation.label("observation"), external.label("external"))
        .where(audit.user_id==user_id, ~redundant),
        select((literal("template:") + template.template_id + literal(":") + template.revision.cast(
            audit.id.type)).label("event_id"), literal("task_template"), template.template_id,
            literal("template.") + template.event, func.date(template.recorded_at/1000000,"unixepoch","+8 hours"),
            template.recorded_at,literal("user"),literal(None),template.snapshot,
               func.json_object("effective_on",template.effective_on,"revision",template.revision),literal(None),
               literal(False), external_template)
        .where(template.user_id==user_id, ~and_(template.event == "restore", restored_by_command)),
    ).subquery()
    query = select(events).where(events.c.business_date.between(start.isoformat(),end.isoformat()))
    if subject_kind is not None:
        query = query.where(events.c.subject_kind==subject_kind)
    if event_type is not None:
        query = query.where(events.c.event_type==event_type)
    if cursor:
        instant,key = _decode(cursor)
        query = query.where(or_(events.c.recorded_at<instant,and_(events.c.recorded_at==instant,events.c.event_id<key)))
    rows = db.execute(query.order_by(events.c.recorded_at.desc(),events.c.event_id.desc()).limit(limit+1)).all()
    items = [{
        "event_id":row.event_id,"subject_kind":row.subject_kind,"subject_key":row.subject_key,
        "event_type":row.event_type,"business_date":row.business_date,
        "recorded_at":EPOCH+timedelta(microseconds=row.recorded_at),"actor_kind":row.actor_kind,
        "actor_user_id":user_id if row.actor_kind=="user" and not row.external else None,
        "source":"external" if row.external else "local",
        "before":loads(row.before_json) if row.before_json else None,"after":loads(row.after_json),
        "result":loads(row.result_json),"related_event_id":row.related_event_id,
        "knowledge":"unknown" if row.event_type=="migration.baseline" else
                    "observed" if row.observation or row.event_type=="entity.observe" else "recorded",
    } for row in rows[:limit]]
    return {"items":items,"next_cursor":_encode(rows[limit-1].recorded_at,rows[limit-1].event_id) if len(rows)>limit else None,
            "coverage":"recorded_events_only"}
