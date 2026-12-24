"""Rebuild daily membership from frozen observations and state transitions."""

from datetime import UTC, date, datetime, time, timedelta
from json import loads

from fastapi import HTTPException
from sqlalchemy import and_, case, func, or_, select, text
from sqlalchemy.orm import Session

from app.core.business_time import SHANGHAI, business_day, utc_now
from app.db.task_entities_v11 import EPOCH, epoch_microseconds
from app.models import AuditEvent
from app.services.habit_stats import completion, daily_stats


_STATE_EVENTS = (
    "entity.observe", "entity.create", "entity.update", "entity.soft-delete", "entity.restore", "entity.purge",
    "task.complete", "task.reopen", "task.skip", "task.restore-skip", "task.soft-delete", "task.restore-from-trash",
)


def coverage_started_at(db: Session, fallback: int) -> int:
    """Singleton coverage row, tolerating legacy DBs that reached v22 without it.

    The earliest recorded audit event is the oldest observation we can prove;
    with no events at all, coverage honestly starts at the fallback instant.
    """
    coverage = db.execute(text("SELECT started_at FROM history_coverage WHERE id=1")).scalar_one_or_none()
    if coverage is not None:
        return int(coverage)
    earliest = db.scalar(select(func.min(AuditEvent.recorded_at)))
    return int(earliest) if earliest is not None else fallback


def read_daily(db: Session, user_id: int, day: date, now: datetime | None = None) -> dict:
    """Keep the end-of-day plan separate from due dates and actual completions."""
    now = now or utc_now()
    today = business_day(now)
    if day > today:
        raise HTTPException(422, "不能查询未来的历史日期")
    start = epoch_microseconds(datetime.combine(day, time.min, SHANGHAI))
    stop = min(start + 86400000000, epoch_microseconds(now) + 1)
    coverage = coverage_started_at(db, epoch_microseconds(now))
    windows = [(coverage, None)]
    if db.scalar(text("PRAGMA user_version")) >= 17:
        imported = db.scalar(text("SELECT min(committed_at) FROM data_import_batches WHERE user_id=:owner"),
                             {"owner": user_id})
        if imported is not None:
            windows = [(int(begin), int(end)) for begin, end in db.execute(text("""
                SELECT source_key,target_key FROM data_import_keys
                WHERE user_id=:owner AND namespace='coverage' AND kind='coverage'
            """), {"owner": user_id})] + [(imported, None)]
            windows.sort(key=lambda item: item[0])
            merged = []
            for low, high in windows:
                if merged and (merged[-1][1] is None or low <= merged[-1][1]):
                    merged[-1] = (merged[-1][0], None if high is None or merged[-1][1] is None
                                  else max(high, merged[-1][1]))
                else:
                    merged.append((low, high))
            windows = merged
            coverage = windows[0][0]
    known = any(low <= start and (high is None or stop <= high) for low, high in windows)
    day_key = day.isoformat()
    event = AuditEvent
    completions = db.scalars(select(event).where(
        event.user_id == user_id, event.business_date == day_key, event.event_type == "task.complete",
        event.recorded_at < stop,
    ).order_by(event.recorded_at,event.id)).all()
    result = {
        "source":"live", "formula_version":1, "date":day_key, "coverage_started_at":EPOCH+timedelta(microseconds=coverage),
        "habits":daily_stats(db,user_id,day,day).days[0].model_dump(mode="json"),
        "recorded_task_completions":len(completions),
        "actual_completion_count":{"value":len(completions) if known else None,
                                   "knowledge":"known" if known else "unknown",
                                   "reason":None if known else "legacy_no_event"},
        "completions":[{"event_id":item.id,"task_id":item.subject_key,"title":loads(item.after_json).get("title"),
                        "completed_at":EPOCH+timedelta(microseconds=item.recorded_at)} for item in completions],
    }
    if coverage >= stop or (not known and (day < today or len(windows) > 1)):
        return {**result, "knowledge":"unknown", "planned_tasks":None,"due_tasks":None,"arrangements":None,
                "task_paths":None,"task_plan":{"done":None,"total":None,"rate":None,"unknown_count":None,
                             "reason":"historical_plan_membership_unknown"}}

    # Candidate selection runs in SQLite. Replay every event of the selected
    # identity, including later moves away, purges and partial revisions.
    window = (
        event.user_id == user_id, event.recorded_at >= coverage, event.recorded_at < stop,
        event.event_type.in_((*_STATE_EVENTS, "relation.link", "relation.update", "relation.unlink")),
    )
    order = (event.recorded_at, text("audit_events.rowid"))

    def candidates(kind, *fields):
        return select(event.subject_key).where(
            *window, event.subject_kind == kind,
            or_(*(func.json_extract(event.after_json, "$." + field) == day_key for field in fields)),
        )

    def replay(*conditions):
        states = {}
        for kind, key, action, payload in db.execute(select(
            event.subject_kind, event.subject_key, event.event_type, event.after_json,
        ).where(*window, *conditions).order_by(*order)):
            identity = kind, key
            if action == "entity.purge":
                states.pop(identity, None)
                continue
            state = loads(payload)
            previous = states.get(identity, {})
            if state.get("revision", 0) >= previous.get("revision", 0):
                states[identity] = {**previous, **state, "id": key}
        return states

    arrangements = replay(event.subject_kind == "arrangement",
                          event.subject_key.in_(candidates("arrangement", "arrangement_date")))
    arranged = [state for state in arrangements.values()
                if state.get("deleted_at") is None and state.get("arrangement_date") == day_key]
    arranged_ids = {state["task_id"] for state in arranged}
    tasks = replay(event.subject_kind == "task", or_(
        event.subject_key.in_(arranged_ids), event.subject_key.in_(candidates("task", "due", "scheduled_date")),
    ))
    due, planned = [], []
    unknown = done = 0
    for (_, key), state in tasks.items():
        if state.get("deleted_at") is not None:
            continue
        if state.get("due") == day_key:
            due.append(state)
        if state.get("scheduled_date") != day_key and key not in arranged_ids:
            continue
        if state.get("life") == "archived" or state.get("outcome") == "skipped":
            continue
        completed_at = state.get("completed_at")
        if state.get("outcome") == "completed":
            if completed_at is None:
                unknown += 1
                continue
            if completed_at < start:
                continue
            done += 1
        sources = (["scheduled"] if state.get("scheduled_date") == day_key else [])
        if key in arranged_ids:
            sources.append("arrangement")
        planned.append({**state,"sources":sources})
    task_paths: dict[str,list[dict]] = {}
    relevant = ({state["id"] for state in due + planned} | arranged_ids
                | {event.subject_key for event in completions})
    paths = {}
    if relevant:
        unlink = event.event_type == "relation.unlink"
        edge_json = case((unlink, event.before_json), else_=event.after_json)
        for removed, payload in db.execute(select(unlink, edge_json).where(
            *window, event.subject_kind == "relation",
            func.json_extract(edge_json, "$.relationship") == "plan_tasks",
            func.json_extract(edge_json, "$.task_id").in_(relevant),
        ).order_by(*order)):
            edge = loads(payload)
            key = edge["task_id"], edge["plan_id"]
            if removed:
                paths.pop(key, None)
            else:
                paths[key] = edge
    states = replay(or_(
        and_(event.subject_kind == "project_plan", event.subject_key.in_({plan for _, plan in paths})),
        and_(event.subject_kind == "phase", event.subject_key.in_(
            {edge["phase_id"] for edge in paths.values() if edge["phase_id"] is not None},
        )),
    )) if paths else {}
    for (task_id, plan_id), edge in sorted(paths.items()):
        plan = states.get(("project_plan",plan_id),{})
        phase = states.get(("phase",edge["phase_id"]),{})
        task_paths.setdefault(task_id,[]).append({
            "plan_id":plan_id,"plan_name":plan.get("name",edge.get("plan_name")),"plan_life":plan.get("life"),
            "plan_deleted":plan.get("deleted_at") is not None if plan else None,
            "phase_id":edge["phase_id"],"phase_name":phase.get("name",edge.get("phase_name")),
            "phase_deleted":phase.get("deleted_at") is not None if phase else None,
        })
    return {**result,"knowledge":"at_capture" if day == today else "known","task_paths":task_paths,
            "planned_tasks":sorted(planned,key=lambda x:x["id"]),"due_tasks":sorted(due,key=lambda x:x["id"]),
            "arrangements":sorted(arranged,key=lambda x:x["id"]),
            "task_plan":{"done":done,"total":len(planned),"rate":completion(done,len(planned)).rate,
                         "unknown_count":unknown,"reason":"legacy_no_event" if unknown else None}}
