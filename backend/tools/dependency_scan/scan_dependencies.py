#!/usr/bin/env python3
"""Read-only dependency direction scanner for LifeOS batch baselines."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

IMPORT_RE = re.compile(
    r"(?:from\s+['\"]([^'\"]+)['\"]|import\s*\(\s*['\"]([^'\"]+)['\"]|import\s+['\"]([^'\"]+)['\"])"
)
SCRIPT_RE = re.compile(
    r"<script\b[^>]*?(?:lang\s*=\s*['\"]ts['\"])?[^>]*>(.*?)</script>",
    re.IGNORECASE | re.DOTALL,
)

PY_FORBIDDEN = {
    "py.models_upward": ("models", frozenset({"routers", "services", "schemas"})),
    "py.schemas_upward": ("schemas", frozenset({"routers", "services"})),
    "py.services_upward": ("services", frozenset({"routers"})),
    "py.db_upward": ("db", frozenset({"routers", "services", "schemas"})),
    "py.core_upward": ("core", frozenset({"routers", "services", "schemas", "models", "db"})),
}

FE_FORBIDDEN = {
    "fe.components_to_stores": ("components", frozenset({"stores"})),
    "fe.stores_to_ui": ("stores", frozenset({"views", "layouts", "components"})),
    "fe.types_upward": (
        "types",
        frozenset({"views", "layouts", "components", "stores", "composables", "router", "mobile"}),
    ),
    "fe.utils_upward": (
        "utils",
        frozenset({"views", "layouts", "components", "stores", "composables", "router", "mobile"}),
    ),
}

FE_LAYERS = frozenset({
    "views", "layouts", "components", "stores", "composables", "types", "utils",
    "config", "theme", "assets", "router", "data", "mobile", "root",
})


@dataclass(frozen=True)
class Violation:
    rule_id: str
    ecosystem: str
    source_file: str
    source_layer: str
    target_layer: str
    import_spec: str


def find_repo_root(start: Path) -> Path:
    cur = start.resolve()
    for candidate in (cur, *cur.parents):
        if (candidate / "backend").exists() and (candidate / "docs").exists():
            return candidate
    raise SystemExit(f"Cannot locate repo root from {start}")


def resolve_scan_root(repo: Path, preferred: Path, fallback: Path | None) -> Path:
    if preferred.exists():
        return preferred.resolve()
    if fallback is not None and fallback.exists():
        return fallback.resolve()
    raise SystemExit(f"Missing scan root: {preferred}")


def py_layer(rel: str) -> str | None:
    top = rel.split("/", 1)[0]
    if top in {"core", "db", "models", "schemas", "services", "routers"}:
        return top
    return None


def iter_py_imports(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError:
        return []
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            found.append(node.module)
        elif isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
    return found


def scan_python(app_root: Path) -> list[Violation]:
    violations: list[Violation] = []
    for path in sorted(app_root.rglob("*.py")):
        rel = path.relative_to(app_root).as_posix()
        source = py_layer(rel)
        if source is None:
            continue
        for module in iter_py_imports(path):
            if not module.startswith("app."):
                continue
            parts = module.split(".")
            target = parts[1] if len(parts) > 1 else "root"
            for rule_id, (layer, banned) in PY_FORBIDDEN.items():
                if source == layer and target in banned:
                    violations.append(
                        Violation(
                            rule_id=rule_id,
                            ecosystem="python",
                            source_file=f"backend/app/{rel}",
                            source_layer=source,
                            target_layer=target,
                            import_spec=module,
                        )
                    )
    return violations


def fe_layer(rel: str) -> str:
    top = rel.split("/", 1)[0]
    if top in FE_LAYERS:
        return top
    return "root" if "/" not in rel else top


def extract_ts_specs(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    chunks = [text]
    if path.suffix == ".vue":
        chunks = [m.group(1) for m in SCRIPT_RE.finditer(text)] or [text]
    specs: list[str] = []
    for chunk in chunks:
        for match in IMPORT_RE.finditer(chunk):
            spec = match.group(1) or match.group(2) or match.group(3)
            if spec:
                specs.append(spec)
    return specs


def resolve_ts_target(path: Path, src_root: Path, spec: str) -> str | None:
    if spec.startswith("@/"):
        rel = spec[2:]
    elif spec.startswith("."):
        try:
            rel = (path.parent / spec).resolve().relative_to(src_root.resolve()).as_posix()
        except Exception:
            return None
    else:
        return None
    for ext in (".ts", ".tsx", ".vue", ".js"):
        if rel.endswith(ext):
            rel = rel[: -len(ext)]
            break
    if rel.endswith("/index"):
        rel = rel[: -len("/index")]
    return rel


def scan_frontend(src_root: Path, label: str, ecosystem: str) -> list[Violation]:
    violations: list[Violation] = []
    files = sorted(
        list(src_root.rglob("*.ts"))
        + list(src_root.rglob("*.tsx"))
        + list(src_root.rglob("*.vue"))
        + list(src_root.rglob("*.js"))
    )
    for path in files:
        if "node_modules" in path.parts:
            continue
        rel = path.relative_to(src_root).as_posix()
        source = fe_layer(rel)
        for spec in extract_ts_specs(path):
            target_rel = resolve_ts_target(path, src_root, spec)
            if target_rel is None:
                continue
            target = fe_layer(target_rel)
            for rule_id, (layer, banned) in FE_FORBIDDEN.items():
                if source == layer and target in banned:
                    violations.append(
                        Violation(
                            rule_id=rule_id,
                            ecosystem=ecosystem,
                            source_file=f"{label}/{rel}",
                            source_layer=source,
                            target_layer=target,
                            import_spec=spec,
                        )
                    )
    return violations


def summarize(violations: list[Violation]) -> dict:
    by_rule = Counter(v.rule_id for v in violations)
    by_eco = Counter(v.ecosystem for v in violations)
    return {
        "total": len(violations),
        "by_rule": dict(sorted(by_rule.items())),
        "by_ecosystem": dict(sorted(by_eco.items())),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, default=None, help="Write baseline JSON path")
    parser.add_argument("--repo", type=Path, default=None, help="Repository root")
    args = parser.parse_args()
    repo = args.repo.resolve() if args.repo else find_repo_root(Path(__file__).resolve())
    sibling = repo.parent
    py_root = resolve_scan_root(repo, repo / "backend" / "app", None)
    fe_root = resolve_scan_root(
        repo, repo / "frontend" / "src", sibling / "lifeos-batch1-frontend" / "src"
    )
    mo_root = resolve_scan_root(
        repo, repo / "mobile" / "src", sibling / "lifeos-batch1-mobile" / "src"
    )

    unique_map = {}
    for item in (
        scan_python(py_root)
        + scan_frontend(fe_root, "frontend/src", "frontend")
        + scan_frontend(mo_root, "mobile/src", "mobile")
    ):
        key = (
            item.rule_id,
            item.ecosystem,
            item.source_file,
            item.source_layer,
            item.target_layer,
            item.import_spec,
        )
        unique_map[key] = item
    unique = sorted(
        unique_map.values(),
        key=lambda v: (v.ecosystem, v.rule_id, v.source_file, v.import_spec),
    )
    summary = summarize(unique)
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "repo_root": str(repo),
        "scan_roots": {
            "python": str(py_root),
            "frontend": str(fe_root),
            "mobile": str(mo_root),
        },
        "scan_root_labels": {
            "python": "backend/app",
            "frontend": "frontend/src" if (repo / "frontend" / "src").exists() else str(fe_root),
            "mobile": "mobile/src" if (repo / "mobile" / "src").exists() else str(mo_root),
        },
        "rules_source": [
            "docs/ENGINEERING.md section 3 frontend module boundaries",
            "docs/ARCHITECTURE.md backend Router/Schema/Service/Model roles",
        ],
        "blocking": False,
        "summary": summary,
        "violations": [asdict(v) for v in unique],
    }

    lines = [
        "LifeOS dependency scan (read-only, non-blocking)",
        f"repo: {repo}",
        f"python root: {payload['scan_roots']['python']}",
        f"frontend root: {payload['scan_roots']['frontend']}",
        f"mobile root: {payload['scan_roots']['mobile']}",
        f"total violations: {summary['total']}",
    ]
    eco = ", ".join(f"{k}={v}" for k, v in summary["by_ecosystem"].items()) or "(none)"
    lines.append(f"by ecosystem: {eco}")
    lines.append("by rule:")
    if summary["by_rule"]:
        lines.extend(f"  {rule}: {count}" for rule, count in summary["by_rule"].items())
    else:
        lines.append("  (none)")
    lines.append("sample violations (up to 20):")
    for item in unique[:20]:
        lines.append(
            f"  [{item.rule_id}] {item.source_file}: "
            f"{item.source_layer} -> {item.target_layer} ({item.import_spec})"
        )
    sys.stdout.write("\n".join(lines) + "\n")
    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        sys.stdout.write(f"wrote JSON baseline: {args.json}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
