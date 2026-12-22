"""Validate immutable history and project audit evidence without operation receipts."""

from hashlib import sha256
from json import loads
from math import isfinite
from typing import Any

from app.db.history_v14 import ENTITY_TABLES
from app.schemas.data_export import COLLECTIONS
from app.services.confirmation_evidence import BASIS, decision_role, evidence_digest, translate_basis


class InvalidExportData(ValueError):
    """The stored data cannot be safely represented in this export format."""


SUBJECTS = {ENTITY_TABLES[c.table.name]: name for name, c in COLLECTIONS.items()
            if c.table.name in ENTITY_TABLES}
SUBJECTS.update(plan_habit="project_plans", task_habit="tasks")

SCALAR_REFS = {
    "task_id": "tasks", "habit_id": "habits", "habitId": "habits", "category_id": "categories",
    "goal_id": "goals", "milestone_id": "milestones", "phase_id": "plan_phases",
    "template_id": "task_templates", "current_completion_id": "audit_events",
    "deletion_event_id": "audit_events", "event_id": "audit_events", "source_event_id": "audit_events",
}
LIST_REFS = {"due_task_ids": "tasks", "released_source_ids": "audit_events"}
ID_CONTEXT = {
    "habits": "habits", "plans": "daily_plans", "tasks": "tasks", "due_tasks": "tasks",
    "planned_tasks": "tasks", "arrangements": "arrangements", "plan_context": "project_plans",
}
CONTRIBUTIONS = {"task": "tasks", "milestone": "milestones", "taskless_plan": "project_plans"}
MICROSECONDS = frozenset(("deleted_at", "completed_at", "archived_at", "recorded_at", "captured_at"))
_RAW_STORAGE_FIELDS = {"payload", "before_json", "after_json", "result_json", "snapshot", "rule_snapshot"}
ALLOWED = ({field for c in COLLECTIONS.values() for field in c.fields} - _RAW_STORAGE_FIELDS
           | set(SCALAR_REFS) | set(LIST_REFS) | {
    "actual_completion_count", "action", "arrangement_time", "arrangements", "at_capture", "business_date",
    "checkin", "completion", "completions", "contributions", "coverage_started_at", "createdAt",
    "created_at_date", "date",
    "due_tasks", "evidence", "goal_name", "habits", "habit_name", "habit_results", "items", "knowledge",
    "legacy_status", "legacy_v1", "legacy_v2", "linked", "links", "manual_source_created", "milestone_name",
    "occurrence", "original_recorded_at", "original_source", "overall", "parent_name", "path_knowledge",
    "paths", "phase_deleted", "phase_name", "plan_context", "plan_deleted", "plan_life", "plan_name",
    "plan_title", "planned_tasks", "plans", "purged", "rate", "reason", "record", "recorded_task_completions",
    "relationship", "rule", "rules", "slot_date", "period_start", "period_end", "source", "sources", "streak",
    "summary", "task_paths", "task_plan", "task_revision", "task_title", "tasks", "timezone", "total", "type",
    "unknown_count", "unlinked", "value", "eligible", "has_task_edges", "daily_history",
    "draft", "amount_per", "threshold_kind", "threshold_value", "threshold_unit",
    "threshold_sources", "threshold_since", "include_history", "manual_done",
    "item_id", "item_kind", "expectation_kind", "expectation_from", "expectation_until",
    "daily_target", "unit", "multi", "goal_id", "longterm_id", "frequency_type",
    "frequency_value", "habit_type", "steps", "sleep_secs", "sleep_score", "resting_hr",
    "avg_sleeping_hr", "synced_at", "last_attempt_at", "last_success_at", "last_error",
    "data_through_date", "backfill_completed_at",
})


def event_key(source_id: str) -> str:
    """Give an opaque historical reference to an event without exporting its command key."""
    return sha256(b"lifeos.user-data/v1/event\0" + source_id.encode("utf-8")).hexdigest()


def _unique_object(pairs: list[tuple[str, Any]]) -> dict:
    row = dict(pairs)
    if len(row) != len(pairs):
        raise InvalidExportData
    return row


def _invalid_constant(_value: str) -> None:
    raise InvalidExportData


def object_text(value: str) -> dict:
    row = loads(value, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    if not isinstance(row, dict):
        raise InvalidExportData
    return row


def historic_object(value: dict, references, *, subject: str | None = None,
                    old_plan: bool = False, audit: bool = False, depth: int = 0,
                    remap=None) -> dict:
    """Apply the v15 historical field inventory and collect typed owner assertions.

    For snapshots this checks a decoded view only. The caller returns their original text.
    """
    if depth > 24:
        raise InvalidExportData
    result = {}
    for key, item in value.items():
        if audit and key == "operation_id":
            continue
        if key == "task_paths" and isinstance(item, dict) and not audit:
            for task_id, paths in item.items():
                references.add("tasks", task_id)
                if not isinstance(paths, list):
                    raise InvalidExportData
                for path in paths:
                    if not isinstance(path, dict):
                        raise InvalidExportData
                    historic_object(path, references, depth=depth + 1)
            continue
        if key not in ALLOWED:
            raise InvalidExportData
        target = SCALAR_REFS.get(key)
        if key == "plan_id":
            target = "daily_plans" if old_plan or value.get("relationship") == "habit_plan_links" else "project_plans"
        if key == "id":
            target = CONTRIBUTIONS.get(value.get("type"), subject)
            if target is None:
                raise InvalidExportData
        if target and item is not None:
            references.add(target, item)
            if remap is not None:
                item = remap(target, item)
            elif audit and target == "audit_events":
                item = event_key(item)
        if key in LIST_REFS:
            if not isinstance(item, list):
                raise InvalidExportData
            target = LIST_REFS[key]
            for linked in item:
                references.add(target, linked)
            if remap is not None:
                item = [remap(target, linked) for linked in item]
            elif audit and target == "audit_events":
                item = [event_key(linked) for linked in item]
        if isinstance(item, dict):
            item = historic_object(item, references, old_plan=old_plan, audit=audit, depth=depth + 1,
                                   remap=remap)
        elif isinstance(item, list):
            if any(isinstance(entry, list) for entry in item):
                raise InvalidExportData
            item = [
                historic_object(entry, references, subject=ID_CONTEXT.get(key), old_plan=old_plan,
                                audit=audit, depth=depth + 1, remap=remap)
                if isinstance(entry, dict) else entry for entry in item
            ]
        if audit:
            if isinstance(item, float):
                if not isfinite(item):
                    raise InvalidExportData
            elif type(item) is int and (key in MICROSECONDS or abs(item) >= 2**53):
                item = str(item)
        if remap is not None and key in MICROSECONDS and isinstance(item, str) and item.lstrip("-").isdigit():
            item = int(item)
        result[key] = item
    return result


def audit_subject(subject_kind: str, before: dict | None, after: dict) -> str:
    subject = SUBJECTS.get(subject_kind)
    if subject_kind == "relation":
        relation = next((part["relationship"] for part in (after, before)
                         if part and "relationship" in part), None)
        if relation not in ("plan_tasks", "goal_plans", "milestone_plans", "goal_tasks",
                            "goal_habits", "habit_plan_links"):
            raise InvalidExportData
        old_plan = relation == "habit_plan_links"
        subject = ("daily_plans" if old_plan else "milestones" if relation == "milestone_plans"
                   else "project_plans" if relation == "plan_tasks" else "goals")
    if subject is None:
        raise InvalidExportData
    return subject


def audit_record(row: dict, references, sequence: int) -> dict:
    subject_kind = row["subject_kind"]
    before, after, effect = (object_text(row.pop(name)) if row[name] is not None else row.pop(name)
                             for name in ("before_json", "after_json", "result_json"))
    subject = audit_subject(subject_kind, before, after)
    old_plan = subject == "daily_plans"
    references.add(subject, row["subject_key"])
    related = row.pop("related_event_id")
    if related is not None:
        references.add("audit_events", related, required=True)
    row.update(event_ref=event_key(row.pop("id")), sequence=sequence,
               related_event_ref=event_key(related) if related is not None else None,
               decision=_portable_decision(subject_kind, row["subject_key"], before, after, references))
    for key, part in (("before", before), ("after", after), ("effect", effect)):
        row[key] = (historic_object(part, references, subject=subject, old_plan=old_plan, audit=True)
                    if part is not None else None)
    return row


def _portable_decision(kind: str, key: str, before: dict | None, after: dict, references) -> dict | None:
    role = decision_role(kind, before, after)
    recorded = after.pop("decision_basis", None)
    proposal = after.pop("proposal_event_id", None)
    if (recorded is not None and role != "proposal") or (proposal is not None and role != "decision"):
        raise InvalidExportData
    if role == "proposal" and recorded is not None:
        basis = BASIS.validate_python(recorded)
        if evidence_digest(basis) != after.get("evidence"):
            raise InvalidExportData

        def entity(target: str, source: str) -> str:
            references.add(target, source)
            return source

        def event(task: str, source: str) -> str:
            references.add("audit_events", (source, "task", task), required=True,
                           columns=("id", "subject_kind", "subject_key"))
            return event_key(source)

        after.pop("evidence")
        return {"kind": "proposal", "basis": translate_basis(basis, entity, event).model_dump(mode="json")}
    if role == "decision" and proposal is not None:
        references.add("audit_events", (proposal, kind, key), required=True,
                       columns=("id", "subject_kind", "subject_key"))
        after.pop("evidence", None)
        return {"kind": "decision", "proposal_event_ref": event_key(proposal)}
    if role == "manual":
        return {"kind": "manual"}
    return {"kind": "unresolved"} if role is not None else None
