"""Validate untrusted format 2 and 3 packages without loading business rows into the target."""

from datetime import date, datetime
from json import loads
from math import isfinite
from collections.abc import Iterator
from hashlib import sha256
from re import fullmatch
from typing import Any
from uuid import UUID

from sqlalchemy import Boolean, Date, DateTime, Float, Integer, String, select, text
from sqlalchemy.orm import Session

from app.db.core_entities_v10 import SYSTEM_CATEGORIES
from app.db.history_v14 import _ADDED_TYPES
from app.db.task_entities_v11 import TASK_ACTIONS
from app.schemas.data_export import COLLECTIONS, EXCLUDED, SENSITIVE
from app.services.data_export import MAX_BYTES, MAX_FIELD_BYTES, MAX_ROWS, canonical_json
from app.services.export_history import MICROSECONDS, SUBJECTS, audit_subject, historic_object, object_text
from app.services.import_provenance import FROZEN, FrozenReferences
from app.services.confirmation_evidence import (
    BASIS, GoalBasis, PhaseBasis, TaskBasis, decision_role, evidence_digest, translate_basis,
)

_MIN_DATE = -(2**63)
_MAX_DATE = 2**63 - 1
_AUDIT_FIELDS = {
    "event_ref", "sequence", "subject_kind", "subject_key", "event_type", "business_date",
    "recorded_at", "actor_kind", "related_event_ref", "before", "after", "effect", "decision",
}
_BOOLEAN_FIELDS = {"completion_time_known", "instance_overridden"}
_ENUMS = {
    "life": ("not_started", "in_progress", "on_hold", "archived"),
    "confirmation": ("active", "pending", "completed"),
    "outcome": ("open", "pending", "completed", "skipped"),
    "priority": ("low", "medium", "high"),
    "time_type": ("long", "short", "custom"),
    "frequency": ("daily", "weekly", "monthly", "yearly"),
    "state": ("active", "paused", "archived"),
    "event": ("create", "edit", "pause", "resume", "archive", "delete", "restore"),
    "frequency_kind": ("daily", "weekly"),
    "status": ("active", "paused", "archived"),
    "effect": ("generated", "supported"),
    "week_start": (0, 1),
}
_EVENT_TYPES = frozenset((*_ADDED_TYPES, *(f"task.{action}" for action in TASK_ACTIONS),
                         "migration.baseline", "habit.checkin", "habit.cancel", "habit.soft-delete",
                         "habit.restore-from-trash", "plan_habit.link", "plan_habit.unlink",
                         "task_habit.link", "task_habit.unlink"))


class InvalidPackage(ValueError):
    def __init__(self, code: str):
        self.code = code


def _require(condition: bool, code: str) -> None:
    if not condition:
        raise InvalidPackage(code)


def _keys(obj: Any, fields) -> None:
    _require(isinstance(obj, dict) and obj.keys() == set(fields), "invalid_fields")


def _microseconds(value: Any) -> None:
    _require(isinstance(value, str) and bool(fullmatch(r"0|-?[1-9][0-9]{0,18}", value))
             and _MIN_DATE <= int(value) <= _MAX_DATE, "invalid_timestamp")


def _digest(value: Any) -> None:
    _require(isinstance(value, str) and fullmatch(r"[0-9a-f]{64}", value) is not None, "invalid_digest")


def _date(value: Any) -> None:
    _require(isinstance(value, str) and date.fromisoformat(value).isoformat() == value, "invalid_date")


def _date_time(value: Any) -> None:
    _require(isinstance(value, str) and value.endswith("Z") and
             datetime.fromisoformat(value).isoformat(timespec="microseconds").replace("+00:00", "Z") == value,
             "invalid_timestamp")


def _walk_limits(value: Any) -> None:
    pending = [(value, 0)]
    count = 0
    while pending:
        current, depth = pending.pop()
        count += 1
        _require(depth <= 32 and count <= 1_000_000, "package_limit")
        if isinstance(current, dict):
            pending.extend((child, depth + 1) for child in current.values())
            pending.extend((key, depth + 1) for key in current)
        elif isinstance(current, list):
            pending.extend((child, depth + 1) for child in current)
        elif isinstance(current, str):
            _require(len(current.encode("utf-8")) <= MAX_FIELD_BYTES, "package_limit")
        elif type(current) is int:
            _require(abs(current) < 2**53, "invalid_integer")
        elif isinstance(current, float):
            _require(isfinite(current), "invalid_number")
        else:
            _require(current is None or type(current) is bool, "invalid_scalar")


def _limit_json_tokens(content: bytes) -> None:
    """Bound containers before the JSON decoder allocates their Python objects."""
    depth = separators = 0
    quoted = escaped = False
    for char in content:
        if quoted:
            if escaped:
                escaped = False
            elif char == 92:
                escaped = True
            elif char == 34:
                quoted = False
        elif char == 34:
            quoted = True
        elif char in (91, 123):
            depth += 1
            _require(depth <= 33, "package_limit")
        elif char in (93, 125):
            depth -= 1
        elif char == 44:
            separators += 1
            _require(separators <= 1_000_000, "package_limit")


def _validate_scalar(field, value: Any) -> None:
    if value is None:
        _require(field.nullable, "invalid_null")
    elif field.name in MICROSECONDS:
        _microseconds(value)
    elif field.name in _BOOLEAN_FIELDS or isinstance(field.type, Boolean):
        _require(type(value) is bool, "invalid_boolean")
    elif isinstance(field.type, Integer):
        if type(value) is not int:
            _microseconds(value)
            _require(abs(int(value)) >= 2**53, "invalid_integer")
    elif isinstance(field.type, DateTime):
        _date_time(value)
    elif isinstance(field.type, Date):
        _date(value)
    elif isinstance(field.type, Float):
        _require(type(value) in (int, float) and not isinstance(value, bool) and isfinite(float(value)),
                 "invalid_number")
    elif field.name != "payload":
        _require(isinstance(value, str), "invalid_text")
        if isinstance(field.type, String) and field.type.length is not None:
            _require(len(value) <= field.type.length, "invalid_text")


class _Historical:
    """Historical subjects may be retired, but typed keys and event references still matter."""
    def __init__(self, events, *, portable: bool = False):
        self.events = events
        self.portable = portable

    def add(self, target: str, key, *, required: bool = False) -> None:
        _require(isinstance(key, str) and bool(key), "invalid_history_reference")
        if target == "audit_events" and (required or self.portable):
            _require((key,) in self.events, "missing_event")


def _audit(row, historical: _Historical) -> None:
    _digest(row["event_ref"])
    _date(row["business_date"])
    _microseconds(row["recorded_at"])
    _require(row["actor_kind"] in ("user", "system", "migration"), "invalid_actor")
    _require(type(row["sequence"]) is int and row["sequence"] > 0, "invalid_sequence")
    _require(isinstance(row["event_type"], str) and row["event_type"] in _EVENT_TYPES
             and isinstance(row["subject_key"], str) and bool(row["subject_key"]), "invalid_event")
    subject = SUBJECTS.get(row["subject_kind"])
    _require(subject is not None or row["subject_kind"] == "relation", "invalid_event")
    event_ref = row["related_event_ref"]
    if event_ref is not None:
        _digest(event_ref)
        historical.add("audit_events", event_ref, required=True)
        related = historical.events[(event_ref,)]
        _require((related["subject_kind"], related["subject_key"]) == (row["subject_kind"], row["subject_key"])
                 and related["sequence"] < row["sequence"], "invalid_event_reference")
    for field in ("before", "after", "effect"):
        data = row[field]
        if field == "before" and data is None:
            continue
        _require(isinstance(data, dict), "invalid_event")
        effective_subject = audit_subject(row["subject_kind"], row["before"], row["after"])
        historic_object(data, historical, subject=effective_subject, old_plan=effective_subject == "daily_plans")


def _frozen(name, row, historical: _Historical, *, rebound: bool = False) -> None:
    from app.schemas.history_snapshot import (
        HistorySnapshotResource, HistorySnapshotResourceV2, HistorySnapshotResourceV3,
    )
    from app.schemas.history_v14 import ProgressResource

    _require(isinstance(row["payload"], str), "invalid_snapshot")
    payload = object_text(row["payload"])
    _walk_limits(payload)
    if name == "history_snapshots":
        model = {1: HistorySnapshotResource, 2: HistorySnapshotResourceV2, 3: HistorySnapshotResourceV3}.get(
            row["schema_version"])
        _require(model is not None, "unsupported_snapshot")
        model.model_validate({**payload, "id": row["id"], "date": row["record_date"],
                              "created_at": row["created_at"], "schema_version": row["schema_version"]})
        historic_object(payload, historical)
    else:
        _require(row["schema_version"] == row["formula_version"] == 1, "unsupported_snapshot")
        ProgressResource.model_validate(payload)
        goal = name == "goal_progress_snapshots"
        _require(rebound or payload["id"] == row["goal_key" if goal else "plan_key"], "invalid_snapshot_identity")
        historic_object(payload, historical, subject="goals" if goal else "project_plans")


def _identity(name, collection) -> tuple[str, ...]:
    if name == "audit_events":
        return ("event_ref",)
    if name in {"preferences", "health_sync_state"}:
        return ()
    if name == "health_daily":
        return ("date",)
    return tuple(column.name for column in collection.table.primary_key.columns
                 if column.name != "user_id")


def _catalog(raw: dict, schema_version: int = 23) -> tuple[dict, dict]:
    _keys(raw, COLLECTIONS)
    indexed = {}
    counts = {}
    total = 0
    for name, collection in COLLECTIONS.items():
        rows = raw[name]
        _require(isinstance(rows, list), "invalid_collection")
        total += len(rows)
        _require(total <= MAX_ROWS, "package_limit")
        counts[name] = len(rows)
        keys = _identity(name, collection)
        indexed[name] = index = {}
        for row in rows:
            fields = _AUDIT_FIELDS if name == "audit_events" else collection.fields
            if name == "habit_checkins" and schema_version == 21:
                fields = tuple(field for field in collection.fields if field != "revision")
            _keys(row, fields)
            key = tuple(row[field] for field in keys)
            _require(all(type(value) in (str, int) and value != "" for value in key), "invalid_identity")
            _require(key not in index, "duplicate_identity")
            index[key] = row
        if name == "audit_events":
            rows.sort(key=lambda row: (row["sequence"], row[keys[0]]))
        else:
            rows.sort(key=lambda row: tuple(int(row[field]) if isinstance(collection.table.c[field].type, Integer)
                                            else row[field] for field in keys))
    return indexed, counts


def _validate_rows(indexed: dict, version: int) -> None:
    historical = _Historical(indexed["audit_events"])
    audit_refs = _Historical(indexed["audit_events"], portable=True)
    for name, collection in COLLECTIONS.items():
        for row in indexed[name].values():
            if name == "audit_events":
                _audit(row, audit_refs)
                continue
            for field in collection.fields:
                if field not in row:
                    continue
                _validate_scalar(collection.table.c[field], row[field])
                if name == "habit_checkins" and field == "state":
                    _require(row[field] in ("actual", "expected", "missed", "skipped"), "invalid_enum")
                elif field in _ENUMS:
                    _require(row[field] in _ENUMS[field], "invalid_enum")
                if field in ("revision", "template_revision", "schema_version", "formula_version"):
                    _require(int(row[field]) > 0, "invalid_revision")
                if field == "time" and row[field] is not None:
                    _require(fullmatch(r"(?:0[0-9]|1[0-9]|2[0-3]):[0-5][0-9]", row[field]) is not None, "invalid_time")
                if field == "date" or field.endswith("_date") or field in {
                    "start_date", "target_date", "end_date", "scheduled_date", "completed_on",
                    "expected_on", "remind_on", "effective_on", "effective_from", "anchor_date",
                    "expectation_from", "expectation_until", "threshold_since", "data_through_date",
                }:
                    if row[field] is not None:
                        _date(row[field])
            for field, target in collection.refs:
                if row[field] is not None:
                    _require((row[field],) in indexed[target], "missing_reference")
            if name in ("plan_tasks", "plan_habits"):
                _require((row["plan_id"],) in indexed["project_plans"], "missing_reference")
                if row["phase_id"] is not None:
                    phase = indexed["plan_phases"].get((row["phase_id"],))
                    _require(phase is not None and phase["plan_id"] == row["plan_id"], "phase_plan_mismatch")
            if name == "habit_rule_versions":
                _require((row["habit_id"],) in indexed["habits"], "missing_reference")
            if name == "habit_checkins":
                _require(row["completed"] == (row["state"] == "actual"), "invalid_checkin_state")
                if row["value"] is not None:
                    _require(float(row["value"]) >= 0, "invalid_number")
            if name == "habit_checkin_sources":
                _require((row["habit_id"], row["checkin_date"]) in indexed["habit_checkins"], "missing_checkin")
                _require(row["kind"] in ("manual", "task", "legacy"), "invalid_enum")
            if name == "item_settings":
                _require(row["item_kind"] in ("habit", "plan", "task"), "invalid_enum")
                _require(row["expectation_kind"] in ("manual", "long", "staged"), "invalid_enum")
                _require(row["frequency_type"] in ("daily", "weekly", "monthly", "interval"), "invalid_enum")
                _require(row["habit_type"] in ("one_step", "continuous"), "invalid_enum")
                _require(row["multi"] in (0, 1), "invalid_enum")
                # Entity may still live in its original table after settings-level conversion.
                present = [indexed[name] for name in ("habits", "daily_plans", "tasks")]
                _require(any((row["item_id"],) in table for table in present), "missing_reference")
                if row["goal_id"] is not None:
                    _require((row["goal_id"],) in indexed["goals"], "missing_reference")
                if row["longterm_id"] is not None:
                    _require((row["longterm_id"],) in indexed["project_plans"], "missing_reference")
            if name in {"milestones", "plan_phases"}:
                if row["threshold_kind"] is not None:
                    _require(row["threshold_kind"] in ("count", "sum"), "invalid_enum")
                _require(row["include_history"] in (0, 1) and row["manual_done"] in (0, 1), "invalid_enum")
                if row["threshold_sources"] is not None:
                    sources = loads(row["threshold_sources"])
                    _require(isinstance(sources, list), "invalid_threshold_sources")
                    kind_map = {"habit": "habits", "plan": "daily_plans", "task": "tasks"}
                    for item in sources:
                        _require(isinstance(item, dict) and item.get("kind") in kind_map
                                 and isinstance(item.get("id"), str) and item["id"], "invalid_threshold_sources")
                        _require(set(item) <= {"kind", "id", "amount_per"}, "invalid_threshold_sources")
                        _require((item["id"],) in indexed[kind_map[item["kind"]]], "missing_reference")
            if name == "health_daily":
                _require(row["source"] == "intervals", "invalid_enum")
            if name == "health_sync_state" and row["last_error"] is not None:
                _require(row["last_error"] in (
                    "not_configured", "auth_failed", "network_error", "upstream_error", "invalid_response",
                ), "invalid_enum")
            if name == "project_plans":
                _require(row["kind"] in ("staged", "ongoing", "temporary"), "invalid_enum")
            if collection.frozen:
                _frozen(name, row, historical, rebound=version == 3)
            if name in ("task_occurrences", "task_template_revisions"):
                field = "snapshot" if name == "task_template_revisions" else "rule_snapshot"
                historic_object(object_text(row[field]), historical)
    _unique_rows(indexed, "daily_plans", lambda row: (row["id"],))
    _unique_rows(indexed, "history_snapshots", lambda row: (row["record_date"],))
    _unique_rows(indexed, "goal_progress_snapshots", lambda row: (row["goal_key"], row["as_of_date"]))
    _unique_rows(indexed, "plan_progress_snapshots", lambda row: (row["plan_key"], row["as_of_date"]))
    _unique_rows(indexed, "task_occurrences", lambda row: (row["template_id"], row["slot_key"]))
    _unique_rows(indexed, "arrangements", lambda row: (row["task_id"], row["arrangement_date"])
                 if row["deleted_at"] is None else None)
    _unique_rows(indexed, "categories", lambda row: (row["name_key"],))
    for task in indexed["tasks"].values():
        completion = task["current_completion_id"]
        _require((task["outcome"] == "completed") == (completion is not None), "invalid_completion")
        if completion is not None:
            event = historical.events[(completion,)]
            _require(event["subject_kind"] == "task" and event["subject_key"] == task["id"]
                     and event["event_type"] in ("task.complete", "migration.baseline"), "invalid_completion")


def _unique_rows(indexed: dict, name: str, make_key) -> None:
    seen = set()
    for row in indexed[name].values():
        key = make_key(row)
        if key is not None:
            _require(key not in seen, "duplicate_business_key")
            seen.add(key)


def _validate_provenance(data: dict, indexed: dict) -> None:
    provenance = data["provenance"]
    _keys(provenance, ("artifacts", "bindings", "coverage"))
    _require(all(isinstance(values, list) for values in provenance.values()), "invalid_provenance")
    artifacts = {}
    for item in provenance["artifacts"]:
        _keys(item, ("collection", "key", "space"))
        name, key, space = item["collection"], tuple(item["key"]), item["space"]
        _require(name in FROZEN and key in indexed[name] and (name, key) not in artifacts
                 and isinstance(space, str) and bool(space), "invalid_frozen_artifact")
        artifacts[name, key] = space
    _require(set(artifacts) == {(name, key) for name in FROZEN for key in indexed[name]}, "missing_frozen_artifact")
    bindings = {}
    for item in provenance["bindings"]:
        _keys(item, ("space", "kind", "source_ref", "entity_ref", "visibility"))
        space, name, source = item["space"], item["kind"], item["source_ref"]
        target = item["entity_ref"]
        _require(name in indexed and name not in FROZEN and (space, name, source) not in bindings
                 and all(isinstance(value, str) and bool(value) for value in (space, source, target)),
                 "invalid_history_binding")
        if name == "audit_events":
            _digest(source)
            _digest(target)
        _require(item["visibility"] == ("live" if (target,) in indexed[name] else "historical"),
                 "invalid_history_binding")
        bindings[space, name, source] = target
    used = set()
    for (name, key), space in artifacts.items():
        row = indexed[name][key]
        refs = FrozenReferences()
        _frozen(name, row, refs, rebound=True)
        used.update((space, kind, source) for kind, source in refs.keys)
        if FROZEN[name] is not None:
            field, kind = FROZEN[name]
            raw = object_text(row["payload"])["id"]
            _require(bindings.get((space, kind, raw)) == row[field], "invalid_snapshot_identity")
    _require(set(bindings) == used, "missing_or_unused_history_binding")
    prior = None
    for index, span in enumerate(provenance["coverage"]):
        _keys(span, ("from_us", "until_us"))
        start, end = span["from_us"], span["until_us"]
        _microseconds(start)
        if end is None:
            _require(index == len(provenance["coverage"]) - 1, "invalid_history_coverage")
        else:
            _microseconds(end)
            _require(int(start) < int(end), "invalid_history_coverage")
        _require(prior is None or int(start) > prior, "invalid_history_coverage")
        prior = int(end) if end is not None else None
    _require(bool(provenance["coverage"]), "invalid_history_coverage")


def validate_package(content: bytes) -> dict:
    """Return a verified static preflight without treating it as a successful replay."""
    _require(len(content) <= MAX_BYTES, "package_limit")
    try:
        _limit_json_tokens(content)
        package = object_text(content.decode("utf-8"))
        _walk_limits(package)
        _keys(package, ("format", "format_version", "export_id", "exported_at", "business_timezone",
                        "source_schema_version", "manifest", "data"))
        version = package["format_version"]
        # format_version 1 is not imported. Supported packages are 2 and 3.
        _require(package["format"] == "lifeos.user-data" and type(version) is int
                 and version in (2, 3) and package["business_timezone"] == "Asia/Shanghai",
                 "unsupported_format")
        schema_version = package["source_schema_version"]
        _require(type(schema_version) is int, "unsupported_format")
        _require(schema_version in (21, 22, 23), "unsupported_schema_version")
        _require(UUID(package["export_id"]).version == 4, "invalid_identity")
        _date_time(package["exported_at"])
        manifest, data = package["manifest"], package["data"]
        _keys(manifest, ("collections", "excluded", "sensitive", "data_sha256"))
        _require(manifest["sensitive"] == list(SENSITIVE), "invalid_manifest")
        # v2 omits provenance. v3 must include the section checked below.
        _keys(data, ("collections", "history_coverage", "provenance") if version == 3
              else ("collections", "history_coverage"))
        _keys(data["history_coverage"], ("started_at",))
        _microseconds(data["history_coverage"]["started_at"])
        _require(manifest["excluded"] == list(EXCLUDED), "invalid_manifest")
        _digest(manifest["data_sha256"])
        # _catalog sorts collections in place. Digest the export order first.
        exported_digest = sha256(canonical_json(data)).hexdigest()
        indexed, counts = _catalog(data["collections"], schema_version)
        _keys(manifest["collections"], COLLECTIONS)
        _require(all(type(n) is int and n == counts[name] for name, n in manifest["collections"].items()),
                 "manifest_count_mismatch")
        _require(exported_digest == manifest["data_sha256"], "digest_mismatch")
        _validate_rows(indexed, version)
        _require([row["sequence"] for row in data["collections"]["audit_events"]]
                 == list(range(1, len(indexed["audit_events"]) + 1)), "invalid_sequence")
        _validate_decisions(data["collections"]["audit_events"])
        if version == 3:
            _validate_provenance(data, indexed)
        return package
    except InvalidPackage:
        raise
    except (ValueError, RecursionError, TypeError, KeyError, AttributeError):
        raise InvalidPackage("invalid_package") from None


def categories_and_target(db: Session, owner: int, package: dict) -> str | None:
    """Check target-local baseline rows, never inspect the alleged source account."""
    categories = COLLECTIONS["categories"].table.c
    expected = dict(SYSTEM_CATEGORIES)

    def baseline(rows) -> bool:
        return len(rows) == len(expected) and {row["system_key"] for row in rows} == expected.keys() and all(
            row["name"] == row["name_key"] == expected[row["system_key"]]
            and row["revision"] == 1 and row["deleted_at"] is None and row["archived_at"] is None for row in rows
        )

    source = package["data"]["collections"]["categories"]
    target = db.execute(select(categories.system_key, categories.name, categories.name_key,
                               categories.revision, categories.deleted_at, categories.archived_at)
                        .where(categories.user_id == owner)).mappings().all()
    if not baseline([row for row in source if row["system_key"] is not None]):
        return "system_category_conflict"
    if any(row["system_key"] is None for row in target):
        return "target_not_empty"
    if not baseline(target):
        return "system_category_conflict"
    preference = COLLECTIONS["preferences"].table.c
    if db.scalar(select(preference.week_start).where(preference.user_id == owner, preference.week_start != 1)) is not None:
        return "target_not_empty"
    for name, collection in COLLECTIONS.items():
        if name in {"categories", "preferences", "habit_rule_versions"}:
            continue
        if db.scalar(select(1).select_from(collection.table)
                     .where(collection.table.c.user_id == owner).limit(1)) is not None:
            return "target_not_empty"
    if db.scalar(text("SELECT 1 FROM data_import_keys WHERE user_id=:owner LIMIT 1"), {"owner": owner}) is not None:
        return "target_not_empty"
    return None


def _validate_basis_shape(basis) -> None:
    def unique(keys) -> None:
        values = list(keys)
        _require(len(values) == len(set(values)), "duplicate_confirmation_input")

    if isinstance(basis, TaskBasis):
        unique(item.task_id for item in basis.tasks)
        if basis.end_date is not None:
            _date(basis.end_date)
        for item in basis.tasks:
            _require((item.outcome == "completed") == (item.event_ref is not None), "invalid_confirmation_reference")
        return
    if isinstance(basis, GoalBasis):
        unique(item.milestone_id for item in basis.milestones)
        for item in basis.milestones:
            if item.completed_at is not None:
                _microseconds(item.completed_at)
        children = basis.plans
    else:
        children = basis.phases
    unique(item.subject_key for item in children)
    for item in children:
        if item.completed_at is not None:
            _microseconds(item.completed_at)
        _validate_basis_shape(item.basis)


def _validate_decisions(rows: list[dict]) -> None:
    events = {row["event_ref"]: row for row in rows}
    pending: dict[tuple[str, str], str] = {}
    for row in rows:
        subject = row["subject_kind"]
        role = decision_role(subject, row["before"], row["after"])
        binding = row["decision"]
        if role is None:
            _require(binding is None, "invalid_confirmation_binding")
            continue
        _require(row["event_type"] == "entity.update" and isinstance(binding, dict), "invalid_confirmation_binding")
        kind = binding.get("kind")
        _require(kind == role or kind == "unresolved", "invalid_confirmation_binding")
        identity = (subject, row["subject_key"])
        previous = (row["before"] or {}).get("confirmation")
        after = row["after"].get("confirmation")
        if kind == "proposal":
            _keys(binding, ("kind", "basis"))
            _require(previous == "active" and after == "pending" and identity not in pending,
                     "invalid_confirmation_binding")
            basis = BASIS.validate_python(binding["basis"])
            allowed = {"goal": (GoalBasis,), "phase": (TaskBasis,), "project_plan": (TaskBasis, PhaseBasis)}
            _require(isinstance(basis, allowed[subject]) and "evidence" not in row["after"],
                     "invalid_confirmation_binding")
            _validate_basis_shape(basis)

            def event(task: str, ref: str) -> str:
                _digest(ref)
                target = events.get(ref)
                _require(target is not None, "missing_confirmation_event")
                _require(target["subject_kind"] == "task" and target["subject_key"] == task
                         and target["sequence"] < row["sequence"]
                         and target["event_type"] in ("task.complete", "migration.baseline"),
                         "invalid_confirmation_reference")
                return ref

            translate_basis(basis, lambda _kind, key: key, event)
        elif kind == "decision":
            _keys(binding, ("kind", "proposal_event_ref"))
            _require(previous == "pending" and after == (
                "active" if row["after"].get("action") == "decline" else "completed"
            ), "invalid_confirmation_binding")
            ref = binding["proposal_event_ref"]
            _digest(ref)
            _require(ref in events, "missing_confirmation_event")
            _require(ref == pending.get(identity) and "evidence" not in row["after"],
                     "invalid_confirmation_reference")
        else:
            _keys(binding, ("kind",))
        if role == "proposal":
            pending[identity] = row["event_ref"]
        elif role in ("decision", "manual"):
            pending.pop(identity, None)


def _recorded_decisions(package: dict) -> Iterator[dict]:
    """Pass through the explicit decision on a format 2 or 3 package.

    A missing decision stays unresolved. Evidence digests do not reconstruct a binding.
    """
    for event in package["data"]["collections"]["audit_events"]:
        if decision_role(event["subject_kind"], event["before"], event["after"]) is None:
            continue
        yield {**event, "decision": event.get("decision") or {"kind": "unresolved"}}


def confirmation_blocker(package: dict) -> str | None:
    if any((event["decision"] or {}).get("kind") == "unresolved" for event in _recorded_decisions(package)):
        return "confirmation_evidence_not_portable"
    return None


def rebuild_confirmation_metadata(db: Session, package: dict, *, owner: int, import_id: str) -> dict[str, dict]:
    """Prepare target audit fields from a validated package and its scoped v16 ID maps."""
    issue = confirmation_blocker(package)
    if issue:
        raise InvalidPackage(issue)
    rows = list(_recorded_decisions(package))
    if not any(row["decision"] and row["decision"]["kind"] == "proposal" for row in rows):
        return {}
    scope = {"owner": owner, "batch": import_id, "namespace": f"v{package['format_version']}"}
    _require(db.scalar(text("""SELECT 1 FROM data_import_batches WHERE id=:batch AND user_id=:owner
        UNION ALL SELECT 1 FROM data_import_keys WHERE import_id=:batch AND user_id=:owner
            AND namespace='load' AND kind='batch' AND source_key='self' AND target_key=:batch LIMIT 1"""),
        scope) is not None, "missing_target_batch")
    planned = db.execute(text("""SELECT kind,source_key,target_key FROM data_import_keys
        WHERE import_id=:batch AND user_id=:owner AND namespace=:namespace"""), scope).all()
    kinds = {"audit_event": "audit_events", "task": "tasks", "goal": "goals", "milestone": "milestones",
             "phase": "plan_phases", "project_plan": "project_plans"}
    if planned:
        for kind in {item.kind for item in planned} & kinds.keys():
            table = COLLECTIONS[kinds[kind]].table.name
            foreign = db.scalar(text(f"""SELECT 1 FROM data_import_keys k
                JOIN {table} t ON t.id=k.target_key
                WHERE k.import_id=:batch AND k.user_id=:owner AND k.namespace=:namespace
                  AND k.kind=:kind AND t.user_id<>k.user_id LIMIT 1"""), {**scope, "kind": kind})
            _require(foreign is None, "cross_account_target_reference")
    event_ids = {row.source_key: row.target_key for row in planned if row.kind == "audit_event"}
    entities = {(kinds[row.kind], row.source_key): row.target_key for row in planned
                if row.kind in kinds and row.kind != "audit_event"}
    _require(len(set(event_ids.values())) == len(event_ids), "duplicate_target_event")
    _require(len({(kind, target) for (kind, _), target in entities.items()}) == len(entities),
             "duplicate_target_entity")
    stored_events = {row.source_key: (row.subject_kind, row.subject_key, row.event_type)
                     for row in db.execute(text("""SELECT k.source_key,a.subject_kind,a.subject_key,a.event_type
                         FROM data_import_keys k JOIN audit_events a ON a.id=k.target_key
                         WHERE k.import_id=:batch AND k.user_id=:owner AND k.namespace=:namespace
                           AND k.kind='audit_event'"""), scope)}
    events = {row["event_ref"]: row for row in package["data"]["collections"]["audit_events"]}

    def event_id(ref: str, subject: str, key: str) -> str:
        expected = (subject, entities[kinds[subject], key], events[ref]["event_type"])
        _require(stored_events.get(ref, expected) == expected, "invalid_target_event")
        return event_ids[ref]

    rewritten: dict[str, dict] = {}
    for row in rows:
        decision = row["decision"]
        if decision is None or decision["kind"] == "manual":
            continue
        try:
            subject, resource = row["subject_kind"], row["subject_key"]
            key = event_id(row["event_ref"], subject, resource)
            if decision["kind"] == "proposal":
                basis = translate_basis(BASIS.validate_python(decision["basis"]),
                                        lambda kind, key: entities[kind, key],
                                        lambda task, ref: event_id(ref, "task", task))
                rewritten[key] = {"decision_basis": basis.model_dump(mode="json"), "evidence": evidence_digest(basis)}
            else:
                proposal = event_id(decision["proposal_event_ref"], subject, resource)
                rewritten[key] = {"proposal_event_id": proposal, "evidence": rewritten[proposal]["evidence"]}
        except KeyError:
            raise InvalidPackage("missing_target_reference") from None
    return rewritten
