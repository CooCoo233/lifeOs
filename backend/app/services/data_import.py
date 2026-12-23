"""Load a verified portable graph inside the caller's SQLite write transaction."""

from collections import defaultdict
from datetime import date, datetime
from json import dumps, loads
from uuid import uuid4

from sqlalchemy import Boolean, Date, DateTime, Float, Integer, text
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.core.business_time import utc_now
from app.db.history_v14 import ENTITY_TABLES
from app.db.portability_v16 import RETENTION_US
from app.db.task_entities_v11 import EPOCH, SHANGHAI, epoch_microseconds
from app.schemas.data_export import COLLECTIONS
from app.services.data_export import canonical_json
from app.services.data_import_preview import (
    _frozen, _identity, _require, categories_and_target, rebuild_confirmation_metadata,
)
from app.services.export_history import MICROSECONDS, audit_subject, historic_object
from app.services.import_provenance import FROZEN, FrozenReferences


_ORDER = (
    "categories", "goals", "project_plans", "milestones", "plan_phases", "daily_plans",
    "habits", "task_templates", "tasks", "habit_rule_versions", "task_template_revisions",
    "task_occurrences", "goal_plans", "milestone_plans", "goal_tasks", "goal_habits",
    "plan_tasks", "plan_habits", "task_habits", "habit_plan_links", "arrangements",
    "habit_checkins", "habit_checkin_sources", "history_snapshots", "goal_progress_snapshots",
    "plan_progress_snapshots", "preferences", "item_settings", "health_daily", "health_sync_state",
)
_KINDS = {name: ENTITY_TABLES.get(collection.table.name, name) for name, collection in COLLECTIONS.items()}
_KINDS.update(categories="category", audit_events="audit_event")
_KEY_INSERT = text("""INSERT INTO data_import_keys
    (import_id,user_id,namespace,kind,source_key,target_key,protected_revision,protected_until)
    VALUES (:batch,:owner,:space,:kind,:source,:target,:revision,:until)""")


def _key(values: tuple) -> str:
    return canonical_json(values).decode()


def _sql_value(column, value):
    if value is None:
        return None
    if column.name in MICROSECONDS or isinstance(column.type, Integer):
        return int(value)
    if isinstance(column.type, Float):
        return float(value)
    if isinstance(column.type, DateTime):
        return datetime.fromisoformat(value)
    if isinstance(column.type, Date):
        return date.fromisoformat(value)
    if isinstance(column.type, Boolean):
        return bool(value)
    return value


class _PortableGraph:
    def __init__(self, db: Session, owner: int, batch: str, package: dict):
        self.db, self.owner, self.batch = db, owner, batch
        self.version = package["format_version"]
        self.events = "event_ref"
        self.collections = package["data"]["collections"]
        self.keys: dict[tuple[str, str], str] = {}
        self.live: set[tuple[str, str]] = set()
        self.identities: list[dict] = []
        self.deleted: list[tuple[str, str, int, int]] = []
        self.system = dict(db.execute(text("""SELECT system_key,id FROM categories
            WHERE user_id=:owner AND system_key IS NOT NULL"""), {"owner": owner}).all())
        for name, rows in self.collections.items():
            for row in rows:
                if name == "audit_events":
                    self.allocate(name, row[self.events])
                elif "id" in row:
                    system_key = row.get("system_key") if name == "categories" else None
                    self.allocate(name, row["id"], self.system[system_key] if system_key else None)
                    self.live.add((name, row["id"]))

    def evidence(self, space: str, kind: str, source: str, target: str, *,
                 revision: int | None = None, until: int | None = None) -> dict:
        return dict(batch=self.batch, owner=self.owner, space=space, kind=kind, source=source,
                    target=target, revision=revision, until=until)

    def allocate(self, name: str, source: str, target: str | None = None) -> str:
        identity = name, source
        if identity not in self.keys:
            self.keys[identity] = target or str(uuid4())
            self.identities.append(self.evidence(f"v{self.version}", _KINDS[name], source, self.keys[identity]))
        return self.keys[identity]

    def add(self, name: str, source: str) -> None:
        # Invoked by the typed historic_object inventory before each reference is remapped.
        _require(isinstance(source, str) and bool(source), "invalid_history_reference")
        if name == "audit_events":
            _require((name, source) in self.keys, "missing_event")
        else:
            self.allocate(name, source)

    def historical(self, name: str, source: str) -> str:
        self.add(name, source)
        return self.keys[name, source]

    def audit_rows(self) -> list[dict]:
        audit = []
        for row in self.collections["audit_events"]:
            kind, key = row["subject_kind"], row["subject_key"]
            subject = audit_subject(kind, row["before"], row["after"])
            related = row["related_event_ref"]
            before, after, effect = (
                historic_object(row[field], self, subject=subject, old_plan=subject == "daily_plans",
                                remap=self.historical) if row[field] is not None else None
                for field in ("before", "after", "effect")
            )
            if row["event_type"] == "entity.purge":
                _require((subject, key) not in self.live, "purged_subject_still_live")
            audit.append(dict(
                id=self.keys["audit_events", row[self.events]], user_id=self.owner, import_id=self.batch,
                subject_kind=kind, subject_key=self.historical(subject, key), event_type=row["event_type"],
                business_date=row["business_date"], recorded_at=int(row["recorded_at"]), actor_kind=row["actor_kind"],
                request_hash="0" * 64, before=before, after=after, effect=effect,
                related_event_id=self.keys["audit_events", related] if related is not None else None,
            ))
        return audit

    def business_rows(self, name: str) -> list[dict]:
        collection = COLLECTIONS[name]
        table = collection.table
        refs = dict(collection.refs)
        if name in {"plan_tasks", "plan_habits"}:
            refs.update(plan_id="project_plans", phase_id="plan_phases")
        if name in {"habit_checkin_sources", "habit_rule_versions"}:
            refs["habit_id"] = "habits"
        if name == "task_template_revisions":
            refs["template_id"] = "task_templates"
        if name.endswith("_progress_snapshots"):
            is_goal = name.startswith("goal_")
            refs["goal_key" if is_goal else "plan_key"] = "goals" if is_goal else "project_plans"
        rows = []
        for source in self.collections[name]:
            if name == "categories" and source["system_key"] is not None:
                continue
            target = dict(source)
            if "id" in source:
                target["id"] = self.keys[name, source["id"]]
            for field, destination in refs.items():
                if source[field] is not None:
                    target[field] = self.historical(destination, source[field])
            if name == "item_settings":
                item_id = source["item_id"]
                collection_name = next(
                    candidate for candidate in ("habits", "daily_plans", "tasks")
                    if (candidate, item_id) in self.keys
                )
                target["item_id"] = self.historical(collection_name, item_id)
                if source["goal_id"] is not None:
                    target["goal_id"] = self.historical("goals", source["goal_id"])
                if source["longterm_id"] is not None:
                    target["longterm_id"] = self.historical("project_plans", source["longterm_id"])
            if name in {"milestones", "plan_phases"} and source.get("threshold_sources"):
                kind_map = {"habit": "habits", "plan": "daily_plans", "task": "tasks"}
                remapped = []
                for item in loads(source["threshold_sources"]):
                    entry = dict(item)
                    entry["id"] = self.historical(kind_map[item["kind"]], item["id"])
                    remapped.append(entry)
                target["threshold_sources"] = dumps(remapped, ensure_ascii=False)
            if name == "habit_checkins":
                # Keep portable state/value; completed must stay false until sources
                # are inserted so the v12 trigger can project it.
                target["state"] = source["state"]
                target["completed"] = False
                # A restored row is a new record here. Do not inherit the source
                # concurrency token, including packages that never stored one.
                target["revision"] = 1
            fields = _identity(name, collection)
            if fields and fields != ("id",):
                self.identities.append(self.evidence(f"v{self.version}", _KINDS[name],
                                                     _key(tuple(source[field] for field in fields)),
                                                     _key(tuple(target[field] for field in fields))))
            if source.get("deleted_at") is not None:
                self.deleted.append((_KINDS[name], target["id"], int(target["revision"]), int(target["deleted_at"])))
            if "user_id" in table.c:
                target["user_id"] = self.owner
            rows.append({field: _sql_value(table.c[field], value)
                         for field, value in target.items() if field in table.c})
        return rows


def _validate_sources(graph: _PortableGraph) -> None:
    collections = graph.collections
    events = {row[graph.events]: row for row in collections["audit_events"]}
    per_event = defaultdict(list)
    sources = {(row["source_event_id"], row["habit_id"], row["checkin_date"]): row
               for row in collections["habit_checkin_sources"]}
    for ref, event in events.items():
        habit, day, event_type = event["subject_key"], event["business_date"], event["event_type"]
        if event_type == "task.complete":
            for effect in event["effect"].get("habit_results", ()):
                source = sources.get((ref, effect["habit_id"], day))
                _require(source is not None and source["kind"] == "task"
                         and source["effect"] == effect["status"], "missing_source_event")
        elif event_type == "habit.checkin" and event["after"].get("manual_source_created") is True:
            source = sources.get((ref, habit, day))
            _require(source is not None and source["kind"] == "manual", "missing_source_event")
        elif event_type == "habit.cancel":
            for canceled in event["effect"].get("released_source_ids", ()):
                source = sources.get((canceled, habit, day))
                _require(source is not None and source["released_by"] == ref, "missing_source_release")
        elif event_type == "task.reopen":
            for effect in event["effect"].get("habit_results", ()):
                if effect["status"] == "reverted" or effect.get("reason") == "other_sources":
                    related = event["related_event_ref"]
                    source = sources.get((related, effect["habit_id"], effect["business_date"]))
                    _require(source is not None and source["released_by"] == ref, "missing_source_release")
    for row in collections["habit_checkin_sources"]:
        event = events[row["source_event_id"]]
        habit, day = row["habit_id"], row["checkin_date"]
        kind = row["kind"]
        _require(event["business_date"] == day, "invalid_source_day")
        if kind == "task":
            valid = event["event_type"] == "task.complete" and any(
                item["habit_id"] == habit and item["status"] == row["effect"]
                and item["business_date"] == day for item in event["effect"].get("habit_results", ())
            )
        else:
            valid = event["subject_kind"] == "habit" and event["subject_key"] == habit
            if kind == "manual":
                valid = valid and event["event_type"] == "habit.checkin" and event["actor_kind"] == "user" and (
                    event["after"].get("manual_source_created") is True
                )
            else:
                valid = valid and event["event_type"] == "migration.baseline" and row["effect"] == "generated"
        _require(valid, "invalid_source_event")
        per_event[event["sequence"]].append((False, row))
        if row["released_by"] is not None:
            release = events[row["released_by"]]
            related = release["related_event_ref"]
            canceled = (release["event_type"] == "habit.cancel" and release["subject_kind"] == "habit"
                        and release["subject_key"] == habit and release["business_date"] == day
                        and release["actor_kind"] == "user"
                        and row["source_event_id"] in release["effect"].get("released_source_ids", ()))
            reopened = (kind == "task" and release["event_type"] == "task.reopen"
                        and related == row["source_event_id"] and any(
                            item["habit_id"] == habit and item["business_date"] == day
                            and (item["status"] == "reverted" or item.get("reason") == "other_sources")
                            for item in release["effect"].get("habit_results", ())))
            _require(release["sequence"] > event["sequence"] and (canceled or reopened),
                     "invalid_source_release")
            per_event[release["sequence"]].append((True, row))
    active = defaultdict(set)
    by_sequence = {event["sequence"]: event for event in events.values()}
    for sequence in sorted(per_event):
        for release, row in per_event[sequence]:
            key = row["habit_id"], row["checkin_date"]
            event_id = row["source_event_id"]
            if release:
                _require(event_id in active[key], "invalid_source_release")
                event = by_sequence[sequence]
                if event["event_type"] == "habit.cancel":
                    _require(set(event["effect"]["released_source_ids"]) >= active[key],
                             "incomplete_habit_cancellation")
                else:
                    change = next(item for item in event["effect"]["habit_results"] if item["habit_id"] == key[0])
                    _require((len(active[key]) > 1) == (change.get("reason") == "other_sources"),
                             "invalid_source_release_effect")
                active[key].remove(event_id)
            else:
                expected = "supported" if active[key] else "generated"
                _require(row["effect"] == expected, "invalid_source_effect")
                active[key].add(event_id)
    for row in collections["habit_checkins"]:
        _require(row["completed"] == bool(active[row["habit_id"], row["checkin_date"]]),
                 "invalid_checkin_projection")


def _validate_task_evidence(graph: _PortableGraph) -> None:
    transitions = {}
    events = {row[graph.events]: row for row in graph.collections["audit_events"]}
    open_states = {"open", "pending"}
    for event in graph.collections["audit_events"]:
        if event["subject_kind"] != "task":
            continue
        kind = event["event_type"]
        if not (kind.startswith("task.") or kind == "migration.baseline"):
            continue
        key, ref = event["subject_key"], event[graph.events]
        before, after = event["before"], event["after"]
        prior = transitions.get(key)
        if kind == "migration.baseline":
            _require(prior is None and after.get("outcome") == "completed", "invalid_task_baseline")
            transitions[key] = (after["revision"], "completed", ref)
            continue
        _require(isinstance(before, dict) and type(before.get("revision")) is int
                 and after.get("revision") == before["revision"] + 1
                 and before.get("life") in {"not_started", "in_progress", "on_hold", "archived"}
                 and after.get("life") in {"not_started", "in_progress", "on_hold", "archived"},
                 "invalid_task_transition")
        old, new = before.get("outcome"), after.get("outcome")
        completion = before.get("current_completion_id")
        if prior is not None:
            old_revision, old_outcome, old_completion = prior
            _require(before["revision"] >= old_revision
                     and (old == old_outcome or (old in open_states and old_outcome in open_states))
                     and completion == old_completion, "invalid_task_history")
        if kind == "task.complete":
            _require(old in open_states and new == "completed"
                     and after.get("current_completion_id") == ref
                     and str(after.get("completed_at")) == event["recorded_at"]
                     and after.get("completion_time_known") in (True, 1), "invalid_task_completion")
        elif kind == "task.reopen":
            related = event["related_event_ref"]
            _require(old == "completed" and new == "open" and related == completion
                     and after.get("current_completion_id") is None, "invalid_task_reopen")
        elif kind == "task.skip":
            _require(old in open_states and new == "skipped", "invalid_task_skip")
        elif kind == "task.restore-skip":
            _require(old == "skipped" and new == "open", "invalid_task_restore_skip")
        else:
            deleted_before, deleted_after = before.get("deleted_at"), after.get("deleted_at")
            deleting = kind == "task.soft-delete" and deleted_before is None and str(deleted_after) == event["recorded_at"]
            restoring = kind == "task.restore-from-trash" and deleted_before is not None and deleted_after is None
            _require((deleting or restoring) and old == new and completion == after.get("current_completion_id"),
                     "invalid_task_trash_transition")
        transitions[key] = (after["revision"], new, after.get("current_completion_id"))
    for task in graph.collections["tasks"]:
        prior = transitions.get(task["id"])
        outcome = task["outcome"]
        if prior is not None:
            revision, derived_outcome, completion = prior
            _require(int(task["revision"]) >= revision and completion == task["current_completion_id"]
                     and (derived_outcome == outcome or {derived_outcome, outcome} <= open_states),
                     "invalid_task_projection")
        else:
            _require(outcome in open_states and task["deleted_at"] is None, "missing_task_history")
        if outcome == "completed":
            completion = events[task["current_completion_id"]]
            _require((task["completion_time_known"] and task["completed_at"] == completion["recorded_at"]
                      and completion["event_type"] == "task.complete") or
                     (not task["completion_time_known"] and task["completed_at"] is None
                      and completion["event_type"] == "migration.baseline"), "invalid_task_completion_time")


def _provenance(graph: _PortableGraph, package: dict, now: datetime) -> list[dict]:
    data = package["data"]
    # Format 2 has no provenance section; record one original namespace.
    # Format 3 must already carry the validated provenance section.
    if graph.version == 2:
        artifacts, tracked = [], set()
        for name in FROZEN:
            for row in graph.collections[name]:
                artifacts.append(dict(collection=name, key=[row["id"]], space="original"))
                seen = FrozenReferences()
                _frozen(name, row, seen)
                tracked.update(seen.keys)
        bindings = [dict(space="original", kind=name, source_ref=key, entity_ref=key)
                    for name, key in sorted(tracked)]
        coverage = [dict(from_us=data["history_coverage"]["started_at"], until_us=None)]
    else:
        origin = data["provenance"]
        artifacts, bindings, coverage = (origin[kind] for kind in ("artifacts", "bindings", "coverage"))
    records = [graph.evidence("frozen", "artifact", _key((row["collection"], row["space"], row["key"][0])),
                              graph.keys[row["collection"], row["key"][0]]) for row in artifacts]
    for row in bindings:
        kind, key = row["kind"], row["entity_ref"]
        target = graph.keys.get((kind, key))
        if target is None:
            target = key if kind == "audit_events" else graph.allocate(kind, key)
        records.append(graph.evidence("history_binding", "binding",
                                      _key((row["space"], kind, row["source_ref"])), target))
    end = epoch_microseconds(datetime.fromisoformat(package["exported_at"]))
    _require(end <= epoch_microseconds(now), "invalid_history_coverage")
    for row in coverage:
        start = int(row["from_us"])
        stop = end if row["until_us"] is None else int(row["until_us"])
        _require(start <= stop <= end, "invalid_history_coverage")
        if start < stop:
            records.append(graph.evidence("coverage", "coverage", str(start), str(stop)))
    return records


def load_package(db: Session, owner: int, preview: str, operation: str, file_sha256: str,
                 package: dict) -> dict:
    """Materialize a format 2 or 3 graph and insert its immutable success receipt last."""
    _require(package["format_version"] in (2, 3), "unsupported_format")
    issue = categories_and_target(db, owner, package)
    _require(issue is None, issue or "")
    batch = str(uuid4())
    graph = _PortableGraph(db, owner, batch, package)
    _validate_task_evidence(graph)
    _validate_sources(graph)
    audit = graph.audit_rows()
    business = {name: graph.business_rows(name) for name in _ORDER}
    provenance = _provenance(graph, package, utc_now())
    db.execute(_KEY_INSERT, graph.evidence("load", "batch", "self", batch))
    if graph.identities:
        db.execute(_KEY_INSERT, graph.identities)
    decisions = rebuild_confirmation_metadata(db, package, owner=owner, import_id=batch)
    for row in audit:
        row["after"].update(decisions.get(row["id"], {}))
        before = row.pop("before")
        row.update(before_json=canonical_json(before).decode() if before is not None else None,
                   after_json=canonical_json(row.pop("after")).decode(),
                   result_json=canonical_json(row.pop("effect")).decode())
    if audit:
        db.execute(text("""INSERT INTO audit_events
            (id,user_id,import_id,subject_kind,subject_key,event_type,business_date,recorded_at,actor_kind,
             request_hash,before_json,after_json,result_json,related_event_id)
            VALUES (:id,:user_id,:import_id,:subject_kind,:subject_key,:event_type,:business_date,:recorded_at,
                    :actor_kind,:request_hash,:before_json,:after_json,:result_json,:related_event_id)"""), audit)
    for name, rows in business.items():
        if not rows:
            continue
        table = COLLECTIONS[name].table
        if name == "history_snapshots":
            db.execute(text("""INSERT INTO history_snapshots(id,user_id,record_date,schema_version,created_at,payload)
                VALUES (:id,:user_id,:record_date,:schema_version,:created_at,:payload)"""), rows)
        elif name == "preferences":
            if rows[0]["week_start"] != 1:
                preference = {**rows[0], "updated_at": utc_now()}
                db.execute(insert(table).values(preference).on_conflict_do_update(
                    index_elements=[table.c.user_id],
                    set_={"week_start": preference["week_start"], "updated_at": preference["updated_at"]},
                ))
        else:
            db.execute(table.insert(), rows)
    now = utc_now()
    committed = epoch_microseconds(now)
    if graph.deleted:
        db.execute(_KEY_INSERT, [
            graph.evidence("retention", kind, key, key, revision=revision,
                           until=max(committed, deleted_at) + RETENTION_US)
            for kind, key, revision, deleted_at in graph.deleted
        ])
    if provenance:
        db.execute(_KEY_INSERT, provenance)
    result = dict(status="committed", import_id=batch, operation_id=operation, preview_id=preview,
                  mode="empty_account", format_version=graph.version, file_sha256=file_sha256,
                  data_sha256=package["manifest"]["data_sha256"], committed_at=now.isoformat(),
                  counts=package["manifest"]["collections"])
    db.execute(text("""INSERT INTO data_import_batches
        (id,user_id,operation_id,preview_id,file_sha256,data_sha256,format_version,committed_at,
         coverage_started_at,result_json)
        VALUES (:import_id,:owner,:operation_id,:preview_id,:file_sha256,:data_sha256,:format_version,
                :tick,:coverage,:result)"""),
        {**result, "owner": owner, "tick": committed, "coverage": int(package["data"]["history_coverage"]["started_at"]),
         "result": canonical_json(result).decode()})
    return result
