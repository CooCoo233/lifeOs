"""Store and project frozen-payload identity spaces independently of live keys."""

import json
from collections import defaultdict
from hashlib import sha256
from itertools import islice

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.schemas.data_export import COLLECTIONS
from app.services.export_history import event_key


FROZEN = {
    "history_snapshots": None,
    "goal_progress_snapshots": ("goal_key", "goals"),
    "plan_progress_snapshots": ("plan_key", "project_plans"),
}


class FrozenReferences:
    def __init__(self):
        self.keys: set[tuple[str, str]] = set()

    def add(self, kind: str, key: str, **_kwargs) -> None:
        if not isinstance(key, str) or not key:
            raise ValueError("invalid frozen reference")
        self.keys.add((kind, event_key(key) if kind == "audit_events" else key))


def _space(batch: str, source: str) -> str:
    return sha256(f"{batch}\0{source}".encode()).hexdigest()


class ExportProvenance:
    def __init__(self, db: Session, owner: int):
        self.artifacts: dict[tuple[str, str], str] = {}
        self.bindings = {}
        self.local_events: dict[str, str] = {}
        self.coverage = []
        self.commit = db.scalar(text(
            "SELECT min(committed_at) FROM data_import_batches WHERE user_id=:owner",
        ), {"owner": owner})
        if self.commit is None:
            return
        rows = db.execute(text("""SELECT import_id,kind,source_key,target_key FROM data_import_keys
            WHERE user_id=:owner AND namespace IN ('frozen','history_binding','coverage')"""), {"owner": owner})
        for batch, kind, source, target in rows:
            if kind == "coverage":
                self.coverage.append((int(source), int(target)))
            elif kind == "artifact":
                name, origin, _ = json.loads(source)
                self.artifacts[name, target] = _space(batch, origin)
            else:
                origin, name, raw = json.loads(source)
                self.bindings[_space(batch, origin), name, raw] = target
        self.usage = defaultdict(set)

    def scope(self, collection: str, key: str) -> str:
        space = self.artifacts.get((collection, key), "local")
        self.usage[space].add((collection, key))
        return space

    def project(self, db: Session, owner: int, references: dict) -> dict:
        targets = defaultdict(set)
        for (_, kind, _), target in references.items():
            targets[kind].add(target)
        live = {}
        for kind, keys in targets.items():
            table = COLLECTIONS[kind].table
            ordered = iter(sorted(keys))
            found = set()
            while chunk := tuple(islice(ordered, 500)):
                found.update(db.scalars(select(table.c.id).where(
                    table.c.id.in_(chunk), table.c.user_id == owner,
                )))
            live[kind] = found
        bindings = []
        for (space, kind, source), target in sorted(references.items()):
            existing = target in live[kind]
            if kind == "audit_events" and (existing or len(target) != 64):
                target = event_key(target)
            bindings.append(dict(space=space, kind=kind, source_ref=source, entity_ref=target,
                                 visibility="live" if existing else "historical"))
        artifacts = [dict(collection=name, key=[key], space=space)
                     for space, items in self.usage.items() for name, key in items]
        spans = sorted([*self.coverage, (self.commit, None)], key=lambda span: span[0])
        merged: list[list] = []
        for start, end in spans:
            if merged and (merged[-1][1] is None or start <= merged[-1][1]):
                if merged[-1][1] is not None:
                    merged[-1][1] = None if end is None else max(merged[-1][1], end)
            else:
                merged.append([start, end])
        return dict(artifacts=sorted(artifacts, key=lambda item: (item["collection"], item["key"])),
                    bindings=bindings,
                    coverage=[dict(from_us=str(start), until_us=str(end) if end is not None else None)
                              for start, end in merged])
