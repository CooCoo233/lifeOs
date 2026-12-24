"""Launch isolated LifeOS development services on Windows."""

import argparse
import logging
import os
import re
import secrets
import shutil
import signal
import socket
import sqlite3
import stat
import subprocess
import sys
import time
from datetime import datetime
from contextlib import closing
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

import msvcrt

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
HOST = "127.0.0.1"
DEV_MARKER = 0x4C4F4445
PROFILE_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
DATABASE_NAME = "lifeos-dev.sqlite"
REVIEW_PROFILE = "f-ui-02-review"
REVIEW_FRONTEND_PORT = 15732
REVIEW_BACKEND_PORT = 18732
logger = logging.getLogger(__name__)


def reject_link(path: Path) -> None:
    """Refuse symlinks, junctions and hard-linked profile files."""
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return
    if (metadata.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or (stat.S_ISREG(metadata.st_mode) and metadata.st_nlink != 1)):
        raise ValueError(f"隔离开发路径不可使用链接：{path.name}")


def validate_database_path(database: Path) -> None:
    """Check the exact development layout before SQLite can open any file."""
    directory = ROOT / ".lifeos-dev"
    if not database.is_absolute() or not database.is_relative_to(directory):
        raise ValueError("数据库必须位于仓库的 .lifeos-dev 目录。")
    parts = database.relative_to(directory).parts
    profile_parts = parts[1:] if parts[:1] == ("_backend",) else parts
    if (len(profile_parts) != 2 or not PROFILE_NAME.fullmatch(profile_parts[0])
            or profile_parts[1] != DATABASE_NAME or ".." in parts):
        raise ValueError("数据库路径不符合隔离开发配置。")
    current = directory
    reject_link(current)
    for part in parts[:-1]:
        current /= part
        reject_link(current)
    for name in (database.name, *(database.name + suffix for suffix in ("-journal", "-wal", "-shm"))):
        candidate = database.with_name(name)
        reject_link(candidate)
        if candidate.exists() and not candidate.is_file():
            raise ValueError(f"隔离开发数据库路径须为普通文件：{name}")
    if database.resolve() != database:
        raise ValueError("数据库解析后的路径与隔离配置不一致。")


def prepare_database(database: Path, env: dict[str, str]) -> int:
    """Initialize a new profile or verify a previously initialized one."""
    validate_database_path(database)
    logger.info("已核对隔离 SQLite 绝对路径：%s", database)
    migrate = [sys.executable, "-B", "-m", "scripts.migrate", "--database", str(database)]
    if not database.exists():
        subprocess.run(migrate, cwd=BACKEND, env=env, check=True)
        with closing(sqlite3.connect(f"{database.as_uri()}?mode=rw", uri=True)) as connection, connection:
            connection.execute(f"PRAGMA application_id = {DEV_MARKER}")

    with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
        if connection.execute("PRAGMA application_id").fetchone() != (DEV_MARKER,):
            raise ValueError("该数据库没有隔离开发标记，请换一个开发配置名。")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if (connection.execute("PRAGMA foreign_key_check").fetchone() is not None
                or connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]):
            raise ValueError("隔离开发数据库校验失败。")
    target = int(subprocess.run(
        [sys.executable, "-B", "-m", "scripts.migrate", "--target-version"],
        cwd=BACKEND, env=env, check=True, capture_output=True, text=True).stdout.strip())
    if version > target:
        raise ValueError(f"数据库版本为 {version}，应用需要 {target}，请换用匹配的代码或开发配置。")
    if version < target:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = database.with_name(f"lifeos-dev-v{version}-backup-{stamp}.sqlite")
        logger.info("数据库版本为 %s，应用需要 %s，自动备份后迁移：%s", version, target, backup)
        try:
            # scripts.migrate 先生成备份并校验源版本，校验通过才升级；失败在此停住。
            subprocess.run([*migrate, "--backup", str(backup)], cwd=BACKEND, env=env, check=True)
        except subprocess.SubprocessError as error:
            raise RuntimeError(
                f"自动迁移失败，数据库仍停在版本 {version}（需要 {target}），未继续启动。"
                f"可手动执行：cd backend; .\\.venv\\Scripts\\python.exe -B -m scripts.migrate "
                f"--database \"{database}\" --backup \"{backup}\"") from error
        with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version != target:
            raise RuntimeError(f"迁移后版本为 {version}，需要 {target}，未继续启动。备份：{backup}")
        logger.info("数据库已自动迁移到版本 %s，备份保留在：%s", version, backup)
    subprocess.run([*migrate, "--check"], cwd=BACKEND, env=env, check=True)
    return version


def wait_for_health(origin: str, service: subprocess.Popen) -> None:
    """Wait for the owned child and verify health over the requested route."""
    deadline = time.monotonic() + 45
    opener = build_opener(ProxyHandler({}))
    while time.monotonic() < deadline:
        if service.poll() is not None:
            raise RuntimeError(f"服务启动失败，退出码 {service.returncode}。")
        try:
            with opener.open(f"{origin}/api/health", timeout=1) as response:
                if response.status == 200:
                    return
        except (URLError, TimeoutError):
            pass
        time.sleep(0.2)
    raise RuntimeError(f"健康检查超时：{origin}/api/health")


def workspace_modes(review: bool) -> tuple[str, str]:
    """Use the full workspace on isolated v17 unless compatibility is requested."""
    if review:
        return "core", "v3"
    mode = os.getenv("VITE_LIFEOS_F3_MODE", "core")
    snapshot = os.getenv("VITE_LIFEOS_SNAPSHOT_API", "v1" if mode == "legacy" else "v3")
    return mode, snapshot


def check_ports(ports: tuple[int, ...]) -> None:
    """Fail early with a clear message when an old session still holds a port."""
    for port in ports:
        with socket.socket() as probe:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                probe.bind((HOST, port))
            except OSError as error:
                raise RuntimeError(
                    f"端口 {port} 已被占用，旧会话可能仍在运行，"
                    "请先关闭旧的启动终端再重试。") from error


def serve(database: Path, frontend_port: int | None, backend_port: int, *, review: bool = False) -> None:
    """Launch loopback-only services, preserving the profile on shutdown."""
    node = None
    if frontend_port is not None:
        node = shutil.which("node")
        if not node or not (FRONTEND / "node_modules" / "vite" / "package.json").is_file():
            raise RuntimeError("请先安装 Node.js 并在 frontend 执行 npm ci。")
    check_ports((backend_port,) if frontend_port is None else (frontend_port, backend_port))

    api = f"http://{HOST}:{backend_port}"
    app = f"http://{HOST}:{frontend_port}" if frontend_port is not None else None
    workspace_mode, snapshot_version = workspace_modes(review)
    inherited = {key: value for key, value in os.environ.items() if not key.startswith("UVICORN_")}
    env = {**inherited, "PYTHON_DOTENV_DISABLED": "1", "LIFEOS_ENV": "development",
           "DATABASE_URL": f"sqlite:///{database.as_posix()}", "AUTH_TRUSTED_ORIGINS": app or api,
           "LIFEOS_DEV_COOKIE_PORT": str(frontend_port if frontend_port is not None else backend_port),
           "SECRET_KEY": secrets.token_hex(32), "ACCESS_TOKEN_EXPIRE_MINUTES": "30",
           "LIFEOS_API_TARGET": api, "LIFEOS_VITE_RUN_DIR": str(database.parent),
           "VITE_LIFEOS_F3_MODE": workspace_mode, "VITE_LIFEOS_SNAPSHOT_API": snapshot_version}
    env.pop("DASHSCOPE_API_KEY", None)
    env.pop("LIFEOS_VITE_TEST", None)
    version = prepare_database(database, env)
    logger.info("已验证隔离开发库 v%s（标记 0x%08X、外键与完整性）：%s", version, DEV_MARKER, database)
    validate_database_path(database)

    services = []
    try:
        backend = subprocess.Popen(
            [sys.executable, "-B", "-m", "uvicorn", "app.main:app",
             "--host", HOST, "--port", str(backend_port), "--workers", "1"],
            cwd=BACKEND, env=env,
        )
        services.append(backend)
        wait_for_health(api, backend)
        if node and app:
            frontend = subprocess.Popen(
                [node, "isolated-vite.mjs", str(frontend_port)],
                cwd=FRONTEND, env=env,
            )
            services.append(frontend)
            wait_for_health(app, frontend)
        logger.info("隔离开发环境已就绪：%s · API 文档 %s/docs · Ctrl+C 停止。", app or api, api)
        while all(child.poll() is None for child in services):
            time.sleep(0.25)
        raise RuntimeError("开发服务意外退出。")
    finally:
        for child in reversed(services):
            if child.poll() is None:
                child.terminate()
        for child in reversed(services):
            child.wait(timeout=10)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", action="store_true", help="启动固定的 core + v3 人工验收环境")
    parser.add_argument("--profile")
    parser.add_argument("--backend-only", action="store_true", help="仅启动 Uvicorn，默认端口为 8001")
    parser.add_argument("--frontend-port", type=int)
    parser.add_argument("--backend-port", type=int)
    args = parser.parse_args()
    if args.review and (args.backend_only or any(value is not None for value in (
            args.profile, args.frontend_port, args.backend_port))):
        parser.error("--review 使用固定的双端口和现有验收库，不接受其他启动选项。")
    profile_name = REVIEW_PROFILE if args.review else ("default" if args.profile is None else args.profile)
    if not PROFILE_NAME.fullmatch(profile_name):
        parser.error("开发配置名须由小写字母、数字、连字符组成，长度不超过 40。")
    if args.backend_only and args.frontend_port is not None:
        parser.error("--backend-only 不接受 --frontend-port。")
    frontend_port = None if args.backend_only else (15173 if args.frontend_port is None else args.frontend_port)
    backend_port = (8001 if args.backend_only else 18171) if args.backend_port is None else args.backend_port
    if args.review:
        frontend_port, backend_port = REVIEW_FRONTEND_PORT, REVIEW_BACKEND_PORT
    ports = (backend_port,) if frontend_port is None else (backend_port, frontend_port)
    if len(set(ports)) != len(ports) or any(not 1024 <= port <= 65535 for port in ports):
        parser.error("开发端口须介于 1024 和 65535，同时启动时须互不相同。")

    try:
        directory = ROOT / ".lifeos-dev"
        profiles = directory / "_backend" if args.backend_only else directory
        profile = profiles / profile_name
        for path in dict.fromkeys((directory, profiles, profile)):
            reject_link(path)
            path.mkdir(exist_ok=True)
        database = profile / DATABASE_NAME
        validate_database_path(database)
        if args.review and not database.is_file():
            raise ValueError("缺少既有人工验收库，请恢复原验收库后再启动。")
        lock_path = profile / "session.lock"
        reject_link(lock_path)
        with lock_path.open("a+b") as lock:
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as error:
                raise RuntimeError("该隔离开发配置已有一个运行中的会话。") from error
            if args.review:
                serve(database, frontend_port, backend_port, review=True)
            else:
                serve(database, frontend_port, backend_port)
    except KeyboardInterrupt:
        logger.info("隔离开发服务已停止。")
    except (OSError, RuntimeError, ValueError, sqlite3.Error, subprocess.SubprocessError) as error:
        logger.error("%s", error)
        return 1
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    signal.signal(signal.SIGBREAK, signal.default_int_handler)
    raise SystemExit(main())
