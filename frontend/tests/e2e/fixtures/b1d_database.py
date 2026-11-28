"""Inspect or seed the Habit joint regression's independently marked database."""
import json
import os
import runpy
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

fixture = runpy.run_path(str(Path(__file__).with_name("database.py")))
db = fixture["database_path"]()
fixture["inspect_isolated_database"](db)
action = sys.argv[1]
if os.environ.get("PYTHON_DOTENV_DISABLED") != "1":
    raise SystemExit("The Habit joint regression requires disabled dotenv.")
mode = "ro" if action == "read" else "rw"
with closing(sqlite3.connect(db.as_uri() + "?mode=" + mode, uri=True)) as connection, connection:
    connection.execute("PRAGMA foreign_keys=ON")
    connection.row_factory = sqlite3.Row
    if action == "read":
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        fk = connection.execute("PRAGMA foreign_key_check").fetchall()
        names = ("habits", "habit_rule_versions", "habit_checkins", "habit_plan_links", "plans", "history_snapshots")
        info = {"integrity": integrity, "fk": len(fk), "counts": {
            name: connection.execute(f"SELECT count(*) FROM {name}").fetchone()[0] for name in names
        }}
        if len(sys.argv) == 3:
            key = sys.argv[2]
            for name in names[1:4]:
                info[name] = [dict(row) for row in connection.execute(
                    f"SELECT * FROM {name} WHERE habit_id = ? ORDER BY 1, 2", (key,)
                )]
        print(json.dumps(info))
    elif action == "snapshot":
        payload = {
            "record": {"date": "2024-11-15", "habits": [{
                "id": "seeded-v1-habit", "name": "旧版冻结阅读", "note": "旧版冻结备注",
                "createdAt": "2024-11-01", "completed": True, "streak": 1,
            }], "plans": [], "tasks": []},
            "summary": {"habits": {"done": 1, "total": 1, "rate": 100},
                        "plans": {"done": 0, "total": 0, "rate": 0},
                        "tasks": {"done": 0, "total": 0, "rate": 0},
                        "overall": {"done": 1, "total": 1, "rate": 100}},
        }
        connection.execute("""INSERT INTO history_snapshots
            (id,user_id,record_date,schema_version,payload,created_at) VALUES
            ('00000000-0000-4000-8000-000000000111',101,'2024-11-15',1,?,'2024-11-15 02:00:00')""",
            (json.dumps(payload, ensure_ascii=False),))
    elif action == "perf":
        for n in range(24):
            key = f"b1d-perf-habit-{n:02d}"
            name = f"验收样本 {n:02d}"
            connection.execute(
                "INSERT INTO habits (id,user_id,name,created_on) VALUES (?,101,?,'2024-11-01')", (key, name))
            connection.execute("""INSERT INTO habit_rule_versions
                (habit_id,effective_from,status,name,frequency_kind) VALUES (?,'2024-11-01','active',?,'daily')""",
                (key, name))
        for n in range(120):
            connection.execute(
                "INSERT INTO plans (id,user_id,plan_date,title,done) VALUES (?,101,?,?,0)",
                (f"b1d-perf-plan-{n:03d}", f"2024-{11 + n % 2:02d}-{1 + n % 27:02d}", f"计划样本 {n:03d}"))
    else:
        raise SystemExit("Unknown B1-D fixture action")
