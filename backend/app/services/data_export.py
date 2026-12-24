"""Produce one bounded, account-owned V1 data package from a SQLite read snapshot."""

import re
from collections.abc import Iterator
from datetime import UTC, date, datetime
from hashlib import sha256
from itertools import islice
from json import dumps, loads
from time import monotonic
from typing import BinaryIO
from uuid import uuid4

from sqlalchemy import LargeBinary, String, Text, case, cast, false, func, literal_column, or_, select, text, tuple_
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.business_time import utc_now
from app.db.migrations import CURRENT_VERSION
from app.db.transactions import begin_read_snapshot
from app.schemas.data_export import COLLECTIONS, EXCLUDED, SENSITIVE, Collection, ExportManifest
from app.schemas.history_snapshot import HistorySnapshotResource, HistorySnapshotResourceV2, HistorySnapshotResourceV3
from app.schemas.history_v14 import ProgressResource
from app.services.export_history import (
    MICROSECONDS, InvalidExportData, audit_record, event_key, historic_object, object_text,
)
from app.db.task_entities_v11 import epoch_microseconds
from app.services.daily_history import coverage_started_at
from app.services.import_provenance import ExportProvenance, FROZEN, FrozenReferences

MAX_BYTES = 32 * 1024 * 1024
MAX_FIELD_BYTES = 1024 * 1024
MAX_ROWS = 100_000
MAX_SECONDS = 30
FETCH_ROWS = 8
_SHORT_ESCAPE = re.compile(r"\\\\|\\[bfnrt]")
_CONTROL = dict(zip("bfnrt", ("0008", "000c", "000a", "000d", "0009"), strict=True))


class ExportLimit(ValueError):
    """The account cannot be exported within the current request budget."""


def canonical_json(value: object) -> bytes:
    """Encode normalized V1 fields, including the single spelling of control escapes."""
    encoded = dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return _SHORT_ESCAPE.sub(
        lambda m: m[0] if m[0] == r"\\" else "\\u" + _CONTROL[m[0][1]], encoded,
    ).encode("utf-8")


def _value(key: str, value: object) -> object:
    if isinstance(value, datetime):
        return (value if value.tzinfo else value.replace(tzinfo=UTC)).astimezone(UTC).isoformat(
            timespec="microseconds").replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    if type(value) is int:
        if key in MICROSECONDS or abs(value) >= 2**53:
            return str(value)
        if key in {"instance_overridden", "completion_time_known", "completed"}:
            return bool(value)
    return value


class _References:
    """Check scoped keys in small batches without loading other accounts' payloads."""

    def __init__(self, db: Session, owner: int):
        self.db = db
        self.owner = owner
        self.keys: dict[tuple[str, tuple[str, ...]], dict[tuple, bool]] = {}

    def add(self, target: str, value: object, *, required: bool = False,
            columns: tuple[str, ...] = ("id",)) -> None:
        key = value if isinstance(value, tuple) else (value,)
        if len(key) != len(columns) or any(not isinstance(item, (str, date)) or not item for item in key):
            raise InvalidExportData
        keys = self.keys.setdefault((target, columns), {})
        keys[key] = keys.get(key, False) or required

    def verify(self) -> None:
        for (target, key_fields), keys in self.keys.items():
            table = COLLECTIONS[target].table
            fields = [table.c[field] for field in key_fields]
            identity = fields[0] if len(fields) == 1 else tuple_(*fields)
            for group in _batches(keys):
                params = [key[0] for key in group] if len(fields) == 1 else list(group)
                found = set()
                for record in self.db.execute(select(*fields, table.c.user_id == self.owner).where(identity.in_(params))):
                    if not record[-1]:
                        raise InvalidExportData
                    found.add(tuple(record[:-1]))
                if any(keys[key] and key not in found for key in group):
                    raise InvalidExportData


def _batches(keys: dict) -> Iterator[tuple]:
    # Stay below SQLite's older 999-parameter limit for keys of up to three columns.
    iterator = iter(keys)
    while batch := tuple(islice(iterator, 300)):
        yield batch


def _select(collection: Collection, name: str, owner: int):
    table = collection.table
    source = table
    if name == "habit_rule_versions":
        habit = COLLECTIONS["habits"].table
        source = table.join(habit, table.c.habit_id == habit.c.id)
        owner_column = habit.c.user_id
    else:
        owner_column = table.c.user_id
    columns = []
    over_limit = []
    for key in collection.fields:
        field = table.c[key]
        if collection.frozen and key == "payload":
            field = cast(field, Text)
        if isinstance(field.type, String):
            excessive = func.length(cast(field, LargeBinary)) > MAX_FIELD_BYTES
            over_limit.append(excessive)
            field = case((~excessive, field)).label(key)
        columns.append(field)
    order = [literal_column("audit_events.rowid")] if name == "audit_events" else table.primary_key.columns
    return select(*columns, or_(false(), *over_limit).label("_over_limit")).select_from(source).where(
        owner_column == owner).order_by(*order).execution_options(yield_per=FETCH_ROWS)


def _frozen(name: str, row: dict, refs, *, rebound: bool = False) -> None:
    payload = object_text(row["payload"])
    if name == "history_snapshots":
        model = {1: HistorySnapshotResource, 2: HistorySnapshotResourceV2, 3: HistorySnapshotResourceV3}.get(
            row["schema_version"])
        if model is None:
            raise InvalidExportData
        model.model_validate({**payload, "id": row["id"], "date": row["record_date"],
                              "created_at": row["created_at"], "schema_version": row["schema_version"]})
        historic_object(payload, refs)
    else:
        if row["schema_version"] != 1 or row["formula_version"] != 1:
            raise InvalidExportData
        ProgressResource.model_validate(payload)
        subject = "goals" if name == "goal_progress_snapshots" else "project_plans"
        identity = row["goal_key" if subject == "goals" else "plan_key"]
        if not rebound and identity != payload["id"]:
            raise InvalidExportData
        historic_object(payload, refs, subject=subject)


def _project(name: str, collection: Collection, row: dict, refs: _References, sequence: int,
             provenance: ExportProvenance, frozen_refs: dict) -> dict:
    if row.pop("_over_limit"):
        raise ExportLimit
    for column, target in collection.refs:
        value = row[column]
        if value is not None:
            refs.add(target, value, required=True)
            if target == "audit_events":
                row[column] = event_key(value)
    if name in {"plan_tasks", "plan_habits"}:
        refs.add("project_plans", row["plan_id"], required=True)
        if row["phase_id"] is not None:
            refs.add("plan_phases", (row["phase_id"], row["plan_id"]), required=True,
                     columns=("id", "plan_id"))
    if name == "habit_checkin_sources":
        refs.add("habit_checkins", (row["habit_id"], row["checkin_date"]), required=True,
                 columns=("habit_id", "checkin_date"))
    if name in {"milestones", "plan_phases"} and row["threshold_sources"]:
        sources = loads(row["threshold_sources"])
        if not isinstance(sources, list):
            raise InvalidExportData
        kind_map = {"habit": "habits", "plan": "daily_plans", "task": "tasks"}
        for item in sources:
            if not isinstance(item, dict) or item.get("kind") not in kind_map or not item.get("id"):
                raise InvalidExportData
            if set(item) - {"kind", "id", "amount_per"}:
                raise InvalidExportData
            refs.add(kind_map[item["kind"]], item["id"], required=True)
    if name == "item_settings":
        # Settings-level kind conversion keeps the entity row in its original table.
        matched = None
        for kind_target in ("habits", "daily_plans", "tasks"):
            table = COLLECTIONS[kind_target].table
            if refs.db.scalar(select(table.c.id).where(
                table.c.id == row["item_id"], table.c.user_id == refs.owner,
            ).limit(1)) is not None:
                matched = kind_target
                break
        if matched is None:
            raise InvalidExportData
        refs.add(matched, row["item_id"], required=True)
        if row["goal_id"] is not None:
            refs.add("goals", row["goal_id"], required=True)
        if row["longterm_id"] is not None:
            refs.add("project_plans", row["longterm_id"], required=True)
    if name == "audit_events":
        if provenance.commit is not None:
            provenance.local_events[event_key(row["id"])] = row["id"]
        row = audit_record(row, refs, sequence)
    elif collection.frozen:
        if provenance.commit is None:
            _frozen(name, row, refs)
        else:
            space = provenance.scope(name, row["id"])
            seen = FrozenReferences()
            _frozen(name, row, seen, rebound=space != "local")
            for kind, source in seen.keys:
                identity = space, kind, source
                if space == "local":
                    if kind == "audit_events":
                        target = frozen_refs.get(identity)
                        if target is None:
                            target = provenance.local_events.get(source, source)
                    else:
                        refs.add(kind, source)
                        target = source
                else:
                    target = provenance.bindings.get(identity)
                    if target is None:
                        raise InvalidExportData
                frozen_refs[identity] = target
            if FROZEN[name] is not None:
                field, kind = FROZEN[name]
                raw = object_text(row["payload"])["id"]
                if frozen_refs[space, kind, raw] != row[field]:
                    raise InvalidExportData
    elif name in {"task_template_revisions", "task_occurrences"}:
        if name == "task_template_revisions":
            refs.add("task_templates", row["template_id"])
        field = "snapshot" if name == "task_template_revisions" else "rule_snapshot"
        historic_object(object_text(row[field]), refs)
    return {key: _value(key, value) for key, value in row.items()}


def _build(db: Session, owner: int, file: BinaryIO, started: float) -> int:
    counts: dict[str, int] = {}
    digest = sha256()
    row_count = 0

    def deadline() -> None:
        if monotonic() - started > MAX_SECONDS:
            raise ExportLimit

    def write(value: bytes, *, data: bool = False) -> None:
        deadline()
        if file.tell() + len(value) > MAX_BYTES:
            raise ExportLimit
        file.write(value)
        if data:
            digest.update(value)

    # This first read pins the database snapshot before any collection is scanned.
    coverage = coverage_started_at(db, epoch_microseconds(utc_now()))
    provenance = ExportProvenance(db, owner)
    frozen_refs: dict = {}
    version = 3 if provenance.commit is not None else 2
    exported_at = utc_now()
    write(b'{"data":')
    write(b'{"collections":{', data=True)
    for name, collection in sorted(COLLECTIONS.items()):
        write((b"," if counts else b"") + canonical_json(name) + b":[", data=True)
        count = 0
        with db.execute(_select(collection, name, owner)) as result:
            for batch in result.mappings().partitions(FETCH_ROWS):
                refs = _References(db, owner)
                projected = []
                for source in batch:
                    row_count += 1
                    if row_count > MAX_ROWS:
                        raise ExportLimit
                    projected.append(_project(name, collection, dict(source), refs, count + len(projected) + 1,
                                              provenance, frozen_refs))
                refs.verify()
                for record in projected:
                    write((b"," if count else b"") + canonical_json(record), data=True)
                    count += 1
        write(b"]", data=True)
        counts[name] = count
    coverage_start = min([provenance.commit, *(start for start, _ in provenance.coverage)]) if version == 3 else coverage
    write(b'},"history_coverage":' + canonical_json({"started_at": str(coverage_start)}), data=True)
    if version == 3:
        write(b',"provenance":' + canonical_json(provenance.project(db, owner, frozen_refs)), data=True)
    write(b"}", data=True)
    envelope = {
        "format": "lifeos.user-data", "format_version": version, "source_schema_version": CURRENT_VERSION,
        "export_id": str(uuid4()), "exported_at": _value("exported_at", exported_at),
        "business_timezone": "Asia/Shanghai",
        "manifest": ExportManifest(collections=counts, excluded=list(EXCLUDED), sensitive=list(SENSITIVE),
                                 data_sha256=digest.hexdigest()).model_dump(),
    }
    write(b"," + canonical_json(envelope)[1:])
    return version


def build_export(db: Session, owner: int, file: BinaryIO) -> tuple[int, int]:
    """Finish the whole package and release the read lock before sending any response."""
    started = monotonic()
    begin_read_snapshot(db)
    driver = db.connection().connection.driver_connection
    driver.set_progress_handler(lambda: int(monotonic() - started > MAX_SECONDS), 5000)
    try:
        with db.no_autoflush:
            version = _build(db, owner, file, started)
    except OperationalError:
        if monotonic() - started > MAX_SECONDS:
            raise ExportLimit from None
        raise
    except (ValueError, TypeError, RecursionError) as error:
        if isinstance(error, (ExportLimit, InvalidExportData)):
            raise
        raise InvalidExportData from None
    finally:
        driver.set_progress_handler(None, 0)
        db.rollback()
    length = file.tell()
    file.seek(0)
    return length, version
