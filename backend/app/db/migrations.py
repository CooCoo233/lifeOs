from collections.abc import Callable

from sqlalchemy import inspect
from sqlalchemy.engine import Connection, Engine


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
_COLUMNS = {
    **_V4_COLUMNS,
    "user_preferences": {"user_id", "week_start", "updated_at"},
}
_PRIMARY_KEYS = {
    "users": ["id"], "habits": ["id"], "habit_checkins": ["habit_id", "checkin_date"], "plans": ["id"],
    "tasks": ["id"],
    "auth_sessions": ["id"], "auth_refresh_uses": ["digest"],
    "history_snapshots": ["id"],
    "user_preferences": ["user_id"],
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
}


def _tables(connection: Connection) -> set[str]:
    return set(inspect(connection).get_table_names())


def _validate_tables(connection: Connection, tables: set[str], *, legacy: bool = False) -> None:
    schema = inspect(connection)
    for table in sorted(tables):
        columns = {column["name"] for column in schema.get_columns(table)}
        expected = _COLUMNS[table]
        if legacy and table == "users" and "nickname" not in columns:
            expected = expected - {"nickname"}
        if columns != expected or schema.get_pk_constraint(table)["constrained_columns"] != _PRIMARY_KEYS[table]:
            raise MigrationError(f"{table} 的列或主键不符合已知结构。")
        if table in _FOREIGN_KEYS:
            column, parent, parent_column, on_delete = _FOREIGN_KEYS[table]
            # SQLite 的 PRAGMA 可准确区分默认禁止删除和 CASCADE。
            keys = connection.exec_driver_sql(f"PRAGMA foreign_key_list({table})").all()
            if [(key[3], key[2], key[4], key[6]) for key in keys] != [(column, parent, parent_column, on_delete)]:
                raise MigrationError(f"{table} 的外键不符合已知结构。")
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


_MIGRATIONS: dict[int, Callable[[Connection], None]] = {
    1: _upgrade_v1, 2: _upgrade_v2, 3: _upgrade_v3, 4: _upgrade_v4, 5: _upgrade_v5,
}
_VERSION_TABLES = {
    1: set(_V1_COLUMNS), 2: set(_V2_COLUMNS), 3: set(_V3_COLUMNS), 4: set(_V4_COLUMNS), 5: set(_COLUMNS),
}
CURRENT_VERSION = max(_MIGRATIONS)


def _validate_version(connection: Connection, version: int) -> None:
    expected = _VERSION_TABLES[version]
    if _tables(connection) != expected:
        raise MigrationError(f"数据库表集合与版本 {version} 不匹配。")
    _validate_tables(connection, expected)


def _version(connection: Connection) -> int:
    return connection.exec_driver_sql("PRAGMA user_version").scalar_one()


def migrate(engine: Engine) -> int:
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
