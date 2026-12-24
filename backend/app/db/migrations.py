import logging
from collections.abc import Callable

from sqlalchemy import inspect
from sqlalchemy.engine import Connection, Engine

from app.db import core_entities_v10, habit_links_v12, history_v14, portability_v16, recurrence_v13, task_entities_v11
from app.db import checkin_revision_v22, habit_delete_v21, habit_frequency_v20, health_v19, portability_v17, simulator_sync_v18, weather_v23

_logger = logging.getLogger(__name__)


class MigrationError(RuntimeError):
    """数据库版本或结构不符合已知的迁移路径。"""


# 冻结迁移使用的 DDL；今后注册 ORM 模型不会改变既有版本。
_V1_USERS = (
    """CREATE TABLE users (
        id INTEGER NOT NULL PRIMARY KEY,
        username VARCHAR(50) NOT NULL,
        nickname VARCHAR(30),
        password_hash VARCHAR(255) NOT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX ix_users_id ON users (id)",
    "CREATE UNIQUE INDEX ix_users_username ON users (username)",
)
_V1_BUSINESS = (
    """CREATE TABLE habits (
        id VARCHAR(36) NOT NULL PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users (id),
        name VARCHAR(30) NOT NULL,
        note VARCHAR(60),
        created_on DATE NOT NULL
    )""",
    "CREATE INDEX ix_habits_user_id ON habits (user_id)",
    """CREATE TABLE habit_checkins (
        habit_id VARCHAR(36) NOT NULL REFERENCES habits (id) ON DELETE CASCADE,
        checkin_date DATE NOT NULL,
        PRIMARY KEY (habit_id, checkin_date)
    )""",
    """CREATE TABLE plans (
        id VARCHAR(36) NOT NULL PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users (id),
        plan_date DATE NOT NULL,
        title VARCHAR(40) NOT NULL,
        time VARCHAR(5),
        done BOOLEAN DEFAULT 0 NOT NULL
    )""",
    "CREATE INDEX ix_plans_user_date ON plans (user_id, plan_date)",
)

_V1_COLUMNS = {
    "users": {"id", "username", "nickname", "password_hash", "created_at", "updated_at"},
    "habits": {"id", "user_id", "name", "note", "created_on"},
    "habit_checkins": {"habit_id", "checkin_date"},
    "plans": {"id", "user_id", "plan_date", "title", "time", "done"},
}
_V2_COLUMNS = {
    **_V1_COLUMNS,
    "tasks": {"id", "user_id", "title", "priority", "status", "due", "note", "created_at", "updated_at"},
}
_V3_COLUMNS = {
    **_V2_COLUMNS,
    "auth_sessions": {"id", "user_id", "refresh_digest", "remember_me", "created_at",
                      "issued_at", "last_activity_at", "expires_at", "revoked_at"},
    "auth_refresh_uses": {"digest", "session_id", "issued_at", "used_at", "expires_at", "replaced_by_digest"},
}
_V4_COLUMNS = {
    **_V3_COLUMNS,
    "history_snapshots": {"id", "user_id", "record_date", "schema_version", "payload", "created_at"},
}
_V5_COLUMNS = {
    **_V4_COLUMNS,
    "user_preferences": {"user_id", "week_start", "updated_at"},
}
_V6_COLUMNS = {
    **_V5_COLUMNS,
    "create_idempotency": {"user_id", "operation", "key", "request_sha256", "response_json", "expires_at"},
}
_V7_COLUMNS = {
    **_V6_COLUMNS,
    "daily_briefs": {
        "id", "brief_date", "timezone", "status", "fetched_at", "published_at", "created_at", "updated_at",
        "scheduled_attempted_at", "manual_attempted_at", "attempt_id", "lease_expires_at", "retry_not_before",
        "last_error_code",
    },
    "daily_brief_items": {
        "id", "brief_id", "category", "title", "summary", "content", "source_name", "source_url", "published_at",
        "display_order", "created_at",
    },
}
_COLUMNS = {**_V7_COLUMNS, "daily_brief_items": _V7_COLUMNS["daily_brief_items"] | {"material_id"}}
_V9_COLUMNS = {
    **_COLUMNS,
    "habit_checkins": _V1_COLUMNS["habit_checkins"] | {"completed", "created_at", "updated_at"},
    "habit_rule_versions": {"habit_id", "effective_from", "status", "name", "note",
                            "frequency_kind", "weekly_target", "created_at"},
    "habit_plan_links": {"habit_id", "plan_id", "user_id"},
}
_PRIMARY_KEYS = {
    "users": ["id"], "habits": ["id"], "habit_checkins": ["habit_id", "checkin_date"], "plans": ["id"],
    "tasks": ["id"],
    "auth_sessions": ["id"], "auth_refresh_uses": ["digest"],
    "history_snapshots": ["id"],
    "user_preferences": ["user_id"],
    "create_idempotency": ["user_id", "operation", "key"],
    "daily_briefs": ["id"], "daily_brief_items": ["id"],
    "habit_rule_versions": ["habit_id", "effective_from"], "habit_plan_links": ["habit_id", "plan_id"],
}
_FOREIGN_KEYS = {
    "habits": ("user_id", "users", "id", "NO ACTION"),
    "habit_checkins": ("habit_id", "habits", "id", "CASCADE"),
    "plans": ("user_id", "users", "id", "NO ACTION"),
    "tasks": ("user_id", "users", "id", "NO ACTION"),
    "auth_sessions": ("user_id", "users", "id", "CASCADE"),
    "auth_refresh_uses": ("session_id", "auth_sessions", "id", "CASCADE"),
    "history_snapshots": ("user_id", "users", "id", "CASCADE"),
    "user_preferences": ("user_id", "users", "id", "CASCADE"),
    "create_idempotency": ("user_id", "users", "id", "CASCADE"),
    "daily_brief_items": ("brief_id", "daily_briefs", "id", "RESTRICT"),
    "habit_rule_versions": ("habit_id", "habits", "id", "CASCADE"),
}


def _tables(connection: Connection) -> set[str]:
    return set(inspect(connection).get_table_names())


def _validate_tables(connection: Connection, tables: set[str], *, legacy: bool = False, version: int = 8) -> None:
    schema = inspect(connection)
    for table in sorted(tables):
        columns = {column["name"] for column in schema.get_columns(table)}
        expected = (_V7_COLUMNS if version < 8 else _COLUMNS if version == 8 else _V9_COLUMNS)[table]
        if version >= 12 and table == "habits":
            expected = expected | {"deleted_at"}
        if version >= 14 and table in ("habits", "plans"):
            expected = expected | {"revision", "deleted_at"}
        if legacy and table == "users" and "nickname" not in columns:
            expected = expected - {"nickname"}
        if columns != expected or schema.get_pk_constraint(table)["constrained_columns"] != _PRIMARY_KEYS[table]:
            raise MigrationError(f"{table} 的列或主键不符合已知结构。")
        if table in _FOREIGN_KEYS:
            column, parent, parent_column, on_delete = _FOREIGN_KEYS[table]
            if table == "habit_checkins" and version >= 9:
                on_delete = "RESTRICT"
            # SQLite 的 PRAGMA 可准确区分默认禁止删除和 CASCADE。
            keys = connection.exec_driver_sql(f"PRAGMA foreign_key_list({table})").all()
            if [(key[3], key[2], key[4], key[6]) for key in keys] != [(column, parent, parent_column, on_delete)]:
                raise MigrationError(f"{table} 的外键不符合已知结构。")
    if "habit_plan_links" in tables:
        keys = connection.exec_driver_sql("PRAGMA foreign_key_list(habit_plan_links)").all()
        if {(k[1], k[2], k[3], k[4], k[6]) for k in keys} != {
            (0, "habits", "habit_id", "id", "RESTRICT"), (1, "habits", "user_id", "user_id", "RESTRICT"),
            (0, "plans", "plan_id", "id", "RESTRICT" if version >= 14 else "CASCADE"),
            (1, "plans", "user_id", "user_id", "RESTRICT" if version >= 14 else "CASCADE"),
        } or len(keys) != 4 or len({k[0] for k in keys}) != 2:
            raise MigrationError("habit_plan_links 的账号外键不符合已知结构。")
        for table in ("habit_checkins", "habit_rule_versions"):
            sql = connection.exec_driver_sql(
                "SELECT sql FROM sqlite_schema WHERE type='table' AND name=?", (table,),
            ).scalar_one()
            if not all("".join(fragment.lower().split()) in "".join(sql.lower().split())
                       for fragment in _V9_CHECKS[table]):
                raise MigrationError(f"{table} 的 CHECK 约束不符合已知结构。")
        triggers = dict(connection.exec_driver_sql(
            "SELECT name, sql FROM sqlite_schema WHERE type='trigger' AND tbl_name LIKE 'habit%'"
        ).all())
        expected_triggers = tuple(
            portability_v17.CHECKIN_RULE if version >= 17 and sql.split()[2] == "habit_checkins_active_rule" else sql
            for sql in _V9_TRIGGERS
        )
        if not all(" ".join(triggers.get(sql.split()[2], "").split()) == " ".join(sql.split())
                   for sql in expected_triggers):
            raise MigrationError("习惯历史保护触发器不符合已知结构。")
    for table, column in (("users", "username"), ("auth_sessions", "refresh_digest")):
        if table not in tables:
            continue
        # 同时识别显式唯一索引和 SQLite 为 UNIQUE 建立的自动索引。
        unique_column = connection.exec_driver_sql(
            """SELECT 1 FROM pragma_index_list(?) AS idx
               JOIN pragma_index_info(idx.name) AS col
               WHERE idx."unique" = 1 AND idx.partial = 0
               GROUP BY idx.name HAVING count(*) = 1 AND min(col.name) = ?""",
            (table, column),
        ).first()
        if unique_column is None:
            raise MigrationError(f"{table}.{column} 缺少唯一约束。")
    if "history_snapshots" in tables:
        unique_keys = schema.get_unique_constraints("history_snapshots")
        if not any(key["column_names"] == ["user_id", "record_date"] for key in unique_keys):
            raise MigrationError("history_snapshots 缺少用户和工作日期的唯一约束。")
    if "user_preferences" in tables:
        columns = schema.get_columns("user_preferences")
        checks = schema.get_check_constraints("user_preferences")
        if any(column["nullable"] for column in columns) or not any(
            "".join(check["sqltext"].lower().split()) == "week_startin(0,1)" for check in checks
        ):
            raise MigrationError("user_preferences 缺少非空约束或周起始日范围约束。")
    if "create_idempotency" in tables:
        columns = schema.get_columns("create_idempotency")
        checks = {"".join(check["sqltext"].lower().split())
                  for check in schema.get_check_constraints("create_idempotency")}
        expiry_index = next((i for i in schema.get_indexes("create_idempotency")
                             if i["name"] == "ix_create_idempotency_expiry"), None)
        operation_check = ("operationin('habits.create','plans.create','tasks.create','v2.create')" if version >= 15
                           else "operationin('habits.create','plans.create','tasks.create')")
        if (
            {column["name"] for column in columns if column["nullable"]} != {"request_sha256", "response_json"}
            or operation_check not in checks
            or "(request_sha256isnull)=(response_jsonisnull)" not in checks
            or expiry_index is None or expiry_index["column_names"] != ["expires_at"]
            or "".join(str(expiry_index["dialect_options"].get("sqlite_where")).lower().split())
            != "response_jsonisnotnull"
        ):
            raise MigrationError("create_idempotency 的清理索引或约束不符合已知结构。")
    if "daily_briefs" in tables:
        item_key = "material_id" if version >= 8 else "category"
        for table, unique in (
            ("daily_briefs", {("brief_date",)}),
            ("daily_brief_items", {("brief_id", item_key), ("brief_id", "display_order")}),
        ):
            if {tuple(k["column_names"]) for k in schema.get_unique_constraints(table)} != unique:
                raise MigrationError(f"{table} 的唯一约束不符合已知结构。")
        triggers = connection.exec_driver_sql(
            "SELECT sql FROM sqlite_master WHERE type = 'trigger' AND tbl_name IN ('daily_briefs','daily_brief_items')"
        ).scalars()
        expected_triggers = _V8_TRIGGERS if version >= 8 else _V7_TRIGGERS
        if {" ".join(sql.split()) for sql in triggers} != {" ".join(sql.split()) for sql in expected_triggers}:
            raise MigrationError("每日简报的历史保护触发器不符合已知结构。")
        if version >= 8:
            checks = schema.get_check_constraints("daily_brief_items")
            column = next(c for c in schema.get_columns("daily_brief_items") if c["name"] == "material_id")
            unique_indexes = [i for i in schema.get_indexes("daily_brief_items") if i["unique"]]
            if (not column["nullable"] or unique_indexes
                    or not any(c["sqltext"] == _V8_MATERIAL_CHECK for c in checks)):
                raise MigrationError("每日简报的素材约束不符合已知结构。")


def _upgrade_v1(connection: Connection) -> None:
    tables = _tables(connection)
    if tables not in (set(), {"users"}, set(_V1_COLUMNS)):
        raise MigrationError("版本 0 的表集合不符合空库、早期认证库或已有四张业务表的结构。")
    _validate_tables(connection, tables, legacy=True)
    if "users" not in tables:
        for statement in _V1_USERS:
            connection.exec_driver_sql(statement)
    elif "nickname" not in {column["name"] for column in inspect(connection).get_columns("users")}:
        connection.exec_driver_sql("ALTER TABLE users ADD COLUMN nickname VARCHAR(30)")
    if "habits" not in tables:
        for statement in _V1_BUSINESS:
            connection.exec_driver_sql(statement)


def _upgrade_v2(connection: Connection) -> None:
    connection.exec_driver_sql(
        """CREATE TABLE tasks (
            id VARCHAR(36) NOT NULL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users (id),
            title VARCHAR(40) NOT NULL,
            priority VARCHAR(6) DEFAULT 'medium' NOT NULL,
            status VARCHAR(5) DEFAULT 'todo' NOT NULL,
            due DATE,
            note TEXT,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            CONSTRAINT ck_tasks_priority CHECK (priority IN ('high', 'medium', 'low')),
            CONSTRAINT ck_tasks_status CHECK (status IN ('todo', 'doing', 'done'))
        )"""
    )
    connection.exec_driver_sql("CREATE INDEX ix_tasks_user_due ON tasks (user_id, due)")


def _upgrade_v3(connection: Connection) -> None:
    connection.exec_driver_sql(
        """CREATE TABLE auth_sessions (
            id VARCHAR(32) NOT NULL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            refresh_digest VARCHAR(64) NOT NULL UNIQUE,
            remember_me BOOLEAN NOT NULL,
            created_at INTEGER NOT NULL,
            issued_at INTEGER NOT NULL,
            last_activity_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            revoked_at INTEGER
        )"""
    )
    connection.exec_driver_sql("CREATE INDEX ix_auth_sessions_user ON auth_sessions (user_id)")
    connection.exec_driver_sql("CREATE INDEX ix_auth_sessions_expiry ON auth_sessions (expires_at)")
    connection.exec_driver_sql(
        """CREATE TABLE auth_refresh_uses (
            digest VARCHAR(64) NOT NULL PRIMARY KEY,
            session_id VARCHAR(32) NOT NULL REFERENCES auth_sessions (id) ON DELETE CASCADE,
            issued_at INTEGER NOT NULL,
            used_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            replaced_by_digest VARCHAR(64) NOT NULL
        )"""
    )
    connection.exec_driver_sql("CREATE INDEX ix_auth_refresh_uses_session ON auth_refresh_uses (session_id)")


def _upgrade_v4(connection: Connection) -> None:
    connection.exec_driver_sql(
        """CREATE TABLE history_snapshots (
            id VARCHAR(36) NOT NULL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            record_date DATE NOT NULL,
            schema_version INTEGER NOT NULL,
            payload JSON NOT NULL,
            created_at DATETIME NOT NULL,
            CONSTRAINT uq_history_snapshots_user_date UNIQUE (user_id, record_date)
        )"""
    )


def _upgrade_v5(connection: Connection) -> None:
    connection.exec_driver_sql(
        """CREATE TABLE user_preferences (
            user_id INTEGER NOT NULL PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
            week_start INTEGER NOT NULL,
            updated_at DATETIME NOT NULL,
            CONSTRAINT ck_user_preferences_week_start CHECK (week_start IN (0, 1))
        )"""
    )


def _upgrade_v6(connection: Connection) -> None:
    connection.exec_driver_sql(
        """CREATE TABLE create_idempotency (
            user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            operation TEXT NOT NULL,
            key TEXT NOT NULL,
            request_sha256 TEXT,
            response_json TEXT,
            expires_at INTEGER NOT NULL,
            PRIMARY KEY (user_id, operation, key),
            CONSTRAINT ck_create_idempotency_operation CHECK (operation IN ('habits.create', 'plans.create', 'tasks.create')),
            CONSTRAINT ck_create_idempotency_payload CHECK ((request_sha256 IS NULL) = (response_json IS NULL))
        )"""
    )
    connection.exec_driver_sql(
        "CREATE INDEX ix_create_idempotency_expiry ON create_idempotency (expires_at) WHERE response_json IS NOT NULL"
    )


_V7_TRIGGERS = (
    """CREATE TRIGGER daily_briefs_no_published_insert BEFORE INSERT ON daily_briefs
       WHEN NEW.status = 'published' OR EXISTS (
           SELECT 1 FROM daily_briefs WHERE status = 'published' AND (id = NEW.id OR brief_date = NEW.brief_date)
       )
       BEGIN SELECT RAISE(ABORT, 'daily brief must be published through a complete draft'); END""",
    """CREATE TRIGGER daily_briefs_publish_complete BEFORE UPDATE ON daily_briefs
       WHEN NEW.status = 'published' AND (
           (SELECT count(*) FROM daily_brief_items WHERE brief_id = NEW.id) NOT BETWEEN 2 AND 4 OR
           (SELECT max(display_order) FROM daily_brief_items WHERE brief_id = NEW.id) <>
           (SELECT count(*) FROM daily_brief_items WHERE brief_id = NEW.id) OR
           (SELECT count(*) FROM daily_brief_items WHERE brief_id = NEW.id AND category IN ('joke','inspiration')) = 1
       )
       BEGIN SELECT RAISE(ABORT, 'daily brief content is incomplete'); END""",
    """CREATE TRIGGER daily_briefs_frozen_update BEFORE UPDATE ON daily_briefs
       WHEN OLD.status = 'published'
       BEGIN SELECT RAISE(ABORT, 'published daily brief is immutable'); END""",
    """CREATE TRIGGER daily_briefs_frozen_delete BEFORE DELETE ON daily_briefs
       WHEN OLD.status = 'published'
       BEGIN SELECT RAISE(ABORT, 'published daily brief is immutable'); END""",
    """CREATE TRIGGER daily_brief_items_frozen_insert BEFORE INSERT ON daily_brief_items
       WHEN EXISTS (SELECT 1 FROM daily_briefs WHERE id = NEW.brief_id AND status = 'published')
         OR EXISTS (SELECT 1 FROM daily_brief_items AS item JOIN daily_briefs AS brief ON brief.id = item.brief_id
                    WHERE item.id = NEW.id AND brief.status = 'published')
       BEGIN SELECT RAISE(ABORT, 'published daily brief items are immutable'); END""",
    """CREATE TRIGGER daily_brief_items_frozen_update BEFORE UPDATE ON daily_brief_items
       WHEN EXISTS (SELECT 1 FROM daily_briefs WHERE id IN (OLD.brief_id, NEW.brief_id) AND status = 'published')
         OR EXISTS (SELECT 1 FROM daily_brief_items AS item JOIN daily_briefs AS brief ON brief.id = item.brief_id
                    WHERE item.id = NEW.id AND brief.status = 'published')
       BEGIN SELECT RAISE(ABORT, 'published daily brief items are immutable'); END""",
    """CREATE TRIGGER daily_brief_items_frozen_delete BEFORE DELETE ON daily_brief_items
       WHEN EXISTS (SELECT 1 FROM daily_briefs WHERE id = OLD.brief_id AND status = 'published')
       BEGIN SELECT RAISE(ABORT, 'published daily brief items are immutable'); END""",
)

_V8_TRIGGERS = (
    _V7_TRIGGERS[0],
    """CREATE TRIGGER daily_briefs_publish_complete BEFORE UPDATE ON daily_briefs
       WHEN NEW.status = 'published' AND (
           (SELECT count(*) FROM daily_brief_items WHERE brief_id = NEW.id) NOT BETWEEN 1 AND 4 OR
           (SELECT max(display_order) FROM daily_brief_items WHERE brief_id = NEW.id) <>
           (SELECT count(*) FROM daily_brief_items WHERE brief_id = NEW.id) OR
           EXISTS (SELECT 1 FROM daily_brief_items WHERE brief_id = NEW.id
                   AND (category <> 'knowledge' OR material_id IS NULL))
       )
       BEGIN SELECT RAISE(ABORT, 'daily brief content is incomplete'); END""",
    *_V7_TRIGGERS[2:],
)
_V8_MATERIAL_CHECK = (
    "material_id IS NULL OR (category = 'knowledge' AND length(trim(material_id)) BETWEEN 1 AND 128)"
)
_V7_ITEMS_SQL = """CREATE TABLE daily_brief_items (
            id VARCHAR(36) NOT NULL PRIMARY KEY,
            brief_id VARCHAR(36) NOT NULL REFERENCES daily_briefs (id) ON DELETE RESTRICT,
            category VARCHAR(12) NOT NULL CHECK (category IN ('joke', 'knowledge', 'inspiration', 'tech_news')),
            title VARCHAR(160) NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 160),
            summary VARCHAR(400) NOT NULL CHECK (length(trim(summary)) BETWEEN 1 AND 400),
            content TEXT NOT NULL CHECK (length(trim(content)) BETWEEN 1 AND 4000),
            source_name VARCHAR(100) NOT NULL CHECK (length(trim(source_name)) BETWEEN 1 AND 100),
            source_url VARCHAR(2048),
            published_at DATETIME,
            display_order INTEGER NOT NULL CHECK (display_order IN (1, 2, 3, 4)),
            created_at DATETIME NOT NULL,
            CONSTRAINT uq_daily_brief_items_category UNIQUE (brief_id, category),
            CONSTRAINT uq_daily_brief_items_order UNIQUE (brief_id, display_order)
        )"""

def _upgrade_v7(connection: Connection) -> None:
    connection.exec_driver_sql(
        """CREATE TABLE daily_briefs (
            id VARCHAR(36) NOT NULL PRIMARY KEY,
            brief_date DATE NOT NULL UNIQUE,
            timezone VARCHAR(32) NOT NULL CHECK (timezone = 'Asia/Shanghai'),
            status VARCHAR(10) NOT NULL CHECK (status IN ('collecting', 'failed', 'published')),
            fetched_at DATETIME,
            published_at DATETIME,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            scheduled_attempted_at DATETIME,
            manual_attempted_at DATETIME,
            attempt_id VARCHAR(36),
            lease_expires_at DATETIME,
            retry_not_before DATETIME,
            last_error_code VARCHAR(32),
            CHECK ((status = 'published') = (fetched_at IS NOT NULL AND published_at IS NOT NULL)),
            CHECK ((status = 'collecting') = (attempt_id IS NOT NULL AND lease_expires_at IS NOT NULL))
        )"""
    )
    connection.exec_driver_sql(_V7_ITEMS_SQL)
    for statement in _V7_TRIGGERS:
        connection.exec_driver_sql(statement)


def _upgrade_v8(connection: Connection) -> None:
    indexes = connection.exec_driver_sql(
        "SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name='daily_brief_items' AND sql IS NOT NULL"
    ).scalars().all()
    for statement in _V7_TRIGGERS:
        connection.exec_driver_sql(f"DROP TRIGGER {statement.split()[2]}")
    connection.exec_driver_sql(_V7_ITEMS_SQL.replace(
        "CREATE TABLE daily_brief_items", "CREATE TABLE daily_brief_items_v8", 1,
    ).replace(
        "CONSTRAINT uq_daily_brief_items_category UNIQUE (brief_id, category),",
        f"material_id VARCHAR(128) CHECK ({_V8_MATERIAL_CHECK}),\n"
        "            CONSTRAINT uq_daily_brief_items_material UNIQUE (brief_id, material_id),",
    ))
    columns = ", ".join(sorted(_V7_COLUMNS["daily_brief_items"]))
    connection.exec_driver_sql(
        f"INSERT INTO daily_brief_items_v8 ({columns}) SELECT {columns} FROM daily_brief_items"
    )
    connection.exec_driver_sql("DROP TABLE daily_brief_items")
    connection.exec_driver_sql("ALTER TABLE daily_brief_items_v8 RENAME TO daily_brief_items")
    for statement in (*indexes, *_V8_TRIGGERS):
        connection.exec_driver_sql(statement)


_V9_CHECKS = {
    "habit_checkins": ("CHECK (completed IN (0, 1))",),
    "habit_rule_versions": (
        "CHECK (status IN ('active','paused','archived'))",
        "CHECK ((frequency_kind = 'daily' AND weekly_target IS NULL) OR "
        "(frequency_kind = 'weekly' AND typeof(weekly_target) = 'integer' AND weekly_target BETWEEN 1 AND 7))",
    ),
}
_V9_TRIGGERS = (
    """CREATE TRIGGER habit_rules_keep_history BEFORE DELETE ON habit_rule_versions
       WHEN OLD.effective_from <= date('now', '+8 hours')
       BEGIN SELECT RAISE(ABORT, 'effective habit rules cannot be deleted'); END""",
    """CREATE TRIGGER habit_checkins_keep_history BEFORE DELETE ON habit_checkins
       BEGIN SELECT RAISE(ABORT, 'habit check-in history cannot be deleted'); END""",
    """CREATE TRIGGER habit_checkins_active_rule BEFORE INSERT ON habit_checkins
       WHEN (SELECT status FROM habit_rule_versions WHERE habit_id = NEW.habit_id
             AND effective_from <= NEW.checkin_date ORDER BY effective_from DESC LIMIT 1) IS NOT 'active'
       BEGIN SELECT RAISE(ABORT, 'habit check-in requires an active rule'); END""",
)


def _upgrade_v9(connection: Connection) -> None:
    connection.exec_driver_sql("""CREATE TABLE habit_rule_versions (
        habit_id VARCHAR(36) NOT NULL REFERENCES habits (id) ON DELETE CASCADE,
        effective_from DATE NOT NULL,
        status VARCHAR(8) NOT NULL, name VARCHAR(30) NOT NULL, note VARCHAR(60),
        frequency_kind VARCHAR(6) NOT NULL, weekly_target INTEGER, created_at DATETIME,
        PRIMARY KEY (habit_id, effective_from),
        """ + ", ".join(_V9_CHECKS["habit_rule_versions"]) + ")")
    connection.exec_driver_sql("""INSERT INTO habit_rule_versions
        (habit_id,effective_from,status,name,note,frequency_kind)
        SELECT id,created_on,'active',name,note,'daily' FROM habits""")
    connection.exec_driver_sql("""CREATE TABLE habit_checkins_v9 (
        habit_id VARCHAR(36) NOT NULL REFERENCES habits (id) ON DELETE RESTRICT,
        checkin_date DATE NOT NULL, completed BOOLEAN NOT NULL DEFAULT 1,
        created_at DATETIME, updated_at DATETIME, PRIMARY KEY (habit_id, checkin_date),
        """ + _V9_CHECKS["habit_checkins"][0] + ")")
    connection.exec_driver_sql("""INSERT INTO habit_checkins_v9 (habit_id,checkin_date)
        SELECT habit_id,checkin_date FROM habit_checkins""")
    early = connection.exec_driver_sql("""SELECT count(*) FROM habit_checkins AS c
        JOIN habits AS h ON h.id = c.habit_id WHERE c.checkin_date < h.created_on""").scalar_one()
    if early:
        _logger.warning("保留 %d 条早于习惯创建日的旧打卡；不纳入有效义务统计。", early)
    connection.exec_driver_sql("DROP TABLE habit_checkins")
    connection.exec_driver_sql("ALTER TABLE habit_checkins_v9 RENAME TO habit_checkins")
    connection.exec_driver_sql("CREATE UNIQUE INDEX ux_habits_id_user ON habits (id, user_id)")
    connection.exec_driver_sql("CREATE UNIQUE INDEX ux_plans_id_user ON plans (id, user_id)")
    connection.exec_driver_sql("""CREATE TABLE habit_plan_links (
        habit_id VARCHAR(36) NOT NULL, plan_id VARCHAR(36) NOT NULL, user_id INTEGER NOT NULL,
        PRIMARY KEY (habit_id, plan_id),
        FOREIGN KEY (habit_id, user_id) REFERENCES habits (id, user_id) ON DELETE RESTRICT,
        FOREIGN KEY (plan_id, user_id) REFERENCES plans (id, user_id) ON DELETE CASCADE
    )""")
    connection.exec_driver_sql("CREATE INDEX ix_habit_plan_links_plan ON habit_plan_links (plan_id)")
    for sql in _V9_TRIGGERS:
        connection.exec_driver_sql(sql)


def _upgrade_v15(connection: Connection) -> None:
    """Extend the receipt namespace while preserving v1 payloads and expired keys."""
    connection.exec_driver_sql("ALTER TABLE create_idempotency RENAME TO create_idempotency_v14")
    connection.exec_driver_sql("DROP INDEX ix_create_idempotency_expiry")
    connection.exec_driver_sql(
        """CREATE TABLE create_idempotency (
            user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            operation TEXT NOT NULL,
            key TEXT NOT NULL,
            request_sha256 TEXT,
            response_json TEXT,
            expires_at INTEGER NOT NULL,
            PRIMARY KEY (user_id, operation, key),
            CONSTRAINT ck_create_idempotency_operation CHECK (operation IN ('habits.create', 'plans.create', 'tasks.create', 'v2.create')),
            CONSTRAINT ck_create_idempotency_payload CHECK ((request_sha256 IS NULL) = (response_json IS NULL))
        )"""
    )
    connection.exec_driver_sql(
        "CREATE INDEX ix_create_idempotency_expiry ON create_idempotency (expires_at) WHERE response_json IS NOT NULL"
    )
    connection.exec_driver_sql("INSERT INTO create_idempotency SELECT * FROM create_idempotency_v14")
    connection.exec_driver_sql("DROP TABLE create_idempotency_v14")


_MIGRATIONS: dict[int, Callable[[Connection], None]] = {
    1: _upgrade_v1, 2: _upgrade_v2, 3: _upgrade_v3, 4: _upgrade_v4, 5: _upgrade_v5, 6: _upgrade_v6,
    7: _upgrade_v7, 8: _upgrade_v8, 9: _upgrade_v9,
    10: core_entities_v10.upgrade,
    11: task_entities_v11.upgrade,
    12: lambda connection: habit_links_v12.upgrade(connection, _V9_TRIGGERS),
    13: recurrence_v13.upgrade,
    14: history_v14.upgrade,
    15: _upgrade_v15,
    16: portability_v16.upgrade,
    17: portability_v17.upgrade,
    18: simulator_sync_v18.upgrade,
    19: health_v19.upgrade,
    20: habit_frequency_v20.upgrade,
    21: habit_delete_v21.upgrade,
    22: checkin_revision_v22.upgrade,
    23: weather_v23.upgrade,
}
_VERSION_TABLES = {
    1: set(_V1_COLUMNS), 2: set(_V2_COLUMNS), 3: set(_V3_COLUMNS), 4: set(_V4_COLUMNS), 5: set(_V5_COLUMNS),
    6: set(_V6_COLUMNS), 7: set(_V7_COLUMNS), 8: set(_COLUMNS), 9: set(_V9_COLUMNS),
    10: set(_V9_COLUMNS) | core_entities_v10.CORE_TABLES,
    11: set(_V9_COLUMNS) | core_entities_v10.CORE_TABLES | task_entities_v11.TABLES,
    12: set(_V9_COLUMNS) | core_entities_v10.CORE_TABLES | task_entities_v11.TABLES | habit_links_v12.NEW_TABLES,
    13: (set(_V9_COLUMNS) | core_entities_v10.CORE_TABLES | task_entities_v11.TABLES
         | habit_links_v12.NEW_TABLES | recurrence_v13.TABLES),
    14: (set(_V9_COLUMNS) | core_entities_v10.CORE_TABLES | task_entities_v11.TABLES
         | habit_links_v12.NEW_TABLES | recurrence_v13.TABLES | history_v14.NEW_TABLES),
}
_VERSION_TABLES[15] = _VERSION_TABLES[14]
_VERSION_TABLES[16] = _VERSION_TABLES[15] | portability_v16.TABLES
_VERSION_TABLES[17] = _VERSION_TABLES[16]
_VERSION_TABLES[18] = _VERSION_TABLES[17] | simulator_sync_v18.TABLES
_VERSION_TABLES[19] = _VERSION_TABLES[18] | health_v19.TABLES
_VERSION_TABLES[20] = _VERSION_TABLES[19]
_VERSION_TABLES[21] = _VERSION_TABLES[20]
_VERSION_TABLES[22] = _VERSION_TABLES[21]
_VERSION_TABLES[23] = _VERSION_TABLES[22] | weather_v23.TABLES
CURRENT_VERSION = max(_MIGRATIONS)


def _validate_version(connection: Connection, version: int) -> None:
    expected = _VERSION_TABLES[version]
    if _tables(connection) != expected:
        raise MigrationError(f"数据库表集合与版本 {version} 不匹配。")
    if version >= 10:
        replaced = {"tasks", "habit_checkins"} if version >= 12 else {"tasks"} if version == 11 else set()
        _validate_tables(connection, _VERSION_TABLES[9] - replaced, version=version)
        overrides = (simulator_sync_v18.OVERRIDES if version >= 18
                     else portability_v17.OVERRIDES if version >= 17 else None)
        if version >= 21 and overrides is not None:
            overrides = {**overrides, **habit_delete_v21.TRIGGERS}
        if not core_entities_v10.validate(connection, overrides=overrides):
            raise MigrationError("V1.0 核心实体的表、约束、索引或触发器不符合已知结构。")
        if version == 11 and not task_entities_v11.validate(connection):
            raise MigrationError("V1.0 任务与安排的表、约束、索引或触发器不符合已知结构。")
        if 12 <= version < 14 and not habit_links_v12.validate(connection):
            raise MigrationError("V1.0 习惯关联、打卡来源或审计结构不符合已知结构。")
        if version == 13 and not recurrence_v13.validate(connection):
            raise MigrationError("V1.0 周期任务模板或周期槽结构不符合已知结构。")
        if version >= 14 and not history_v14.validate(
            connection, audit_column=(
                portability_v17.AUDIT_COLUMN if version >= 17
                else portability_v16.AUDIT_COLUMN if version == 16 else None
            ),
            overrides=overrides,
            table_overrides=(
                {"habit_checkins": checkin_revision_v22.CHECKIN_SQL} if version >= 22
                else simulator_sync_v18.TABLE_OVERRIDES if version >= 18 else None
            ),
        ):
            raise MigrationError("V1.0 历史、快照或回收保护结构不符合已知结构。")
        if ((version == 16 and not portability_v16.validate(connection))
                or (version >= 17 and not portability_v17.validate(connection))):
            raise MigrationError("导入批次、标识映射或清理保护不符合已知结构。")
        if version >= 18 and not simulator_sync_v18.validate(
            connection,
            item_settings_sql=habit_frequency_v20.ITEM_SETTINGS_SQL if version >= 20 else None,
            checkin_sql=checkin_revision_v22.CHECKIN_SQL if version >= 22 else None,
        ):
            raise MigrationError("模拟器同步的设置、打卡状态或阈值结构不符合已知结构。")
        if version >= 19 and not health_v19.validate(connection):
            raise MigrationError("健康数据表结构不符合已知结构。")
        if version >= 20 and not habit_frequency_v20.validate(connection):
            raise MigrationError("习惯频率与类型结构不符合已知结构。")
        if version >= 21 and not habit_delete_v21.validate(connection):
            raise MigrationError("习惯删除触发器结构不符合已知结构。")
        if version >= 22 and not checkin_revision_v22.validate(connection):
            raise MigrationError("打卡版本列结构不符合已知结构。")
        if version >= 23 and not weather_v23.validate(connection):
            raise MigrationError("天气设置表结构不符合已知结构。")
    else:
        _validate_tables(connection, expected, version=version)


def _version(connection: Connection) -> int:
    return connection.exec_driver_sql("PRAGMA user_version").scalar_one()


def migrate(engine: Engine, *, verify: Callable[[Connection, int], None] | None = None) -> int:
    """显式升级数据库；结构、数据约束和版本号在同一写事务内提交。"""
    with engine.begin() as connection:
        if connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() != 1:
            raise MigrationError("迁移连接必须启用 SQLite 外键约束。")
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        version = _version(connection)
        if not 0 <= version <= CURRENT_VERSION:
            raise MigrationError(f"不支持数据库版本 {version}，当前程序最高支持 {CURRENT_VERSION}。")
        if version:
            _validate_version(connection, version)
        for target in range(version + 1, CURRENT_VERSION + 1):
            _MIGRATIONS[target](connection)
            _validate_version(connection, target)
            connection.exec_driver_sql(f"PRAGMA user_version = {target}")
        if connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
            raise MigrationError("数据库外键检查失败；迁移未提交。")
        if verify is not None:
            verify(connection, CURRENT_VERSION)
    return CURRENT_VERSION


def require_current_schema(engine: Engine) -> None:
    """启动时只校验；版本不符时提示使用显式迁移入口。"""
    with engine.connect() as connection:
        version = _version(connection)
        if version != CURRENT_VERSION:
            raise MigrationError(
                f"数据库版本为 {version}，应用需要 {CURRENT_VERSION}。"
                "请先按交接文档备份并使用 python -m scripts.migrate。"
            )
        _validate_version(connection, version)
