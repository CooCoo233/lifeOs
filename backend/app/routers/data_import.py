"""Owner-scoped preview and commit for format 2 and 3 user-data packages."""

from asyncio import timeout
from datetime import timedelta
from hashlib import sha256
from tempfile import TemporaryFile
from threading import BoundedSemaphore, Lock
from time import monotonic
from typing import BinaryIO
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from pydantic import UUID4
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.business_time import utc_now
from app.db.database import create_db_engine
from app.db.migrations import migrate
from app.db.transactions import begin_read_snapshot, immediate_transaction, is_sqlite_busy
from app.dependencies import CurrentUser, Database
from app.schemas.data_import import ImportCommit
from app.services.data_export import MAX_BYTES
from app.services.data_import import load_package
from app.services.data_import_preview import InvalidPackage, categories_and_target, confirmation_blocker, validate_package
from app.services.data_import_receipts import committed_import, import_result

router = APIRouter(prefix="/v2/data-import", tags=["data"])
_CACHE_LIMIT = 256
_TTL = timedelta(hours=24)
_previews: dict[tuple[int, str], dict] = {}
_files: dict[tuple[int, str], tuple[BinaryIO, int]] = {}
_FILE_BUDGET = 256 * 1024 * 1024
_lock = Lock()
_upload_slots = BoundedSemaphore(2)
_active_owners: set[int] = set()
_PRIVATE = {"Cache-Control": "no-store"}


def _fail(status: int, code: str) -> None:
    raise HTTPException(status, {"code": code}, headers=_PRIVATE)


def _cached(key: tuple[int, str], file_sha256: str | None = None) -> dict | None:
    with _lock:
        now = utc_now()
        for expired in [key for key, value in _previews.items() if value["expires_at"] <= now]:
            if expired in _files:
                _files.pop(expired)[0].close()
        for expired in [key for key, value in _previews.items() if value["expires_at"] + _TTL <= now]:
            del _previews[expired]
        item = _previews.get(key)
        if item is not None:
            if item["expires_at"] <= now:
                _fail(410, "preview_expired")
            if file_sha256 is not None and item["file_sha256"] != file_sha256:
                _fail(409, "preview_conflict")
        return item


async def _upload(request: Request) -> bytes:
    if (request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json"
            or request.headers.get("content-encoding", "identity").lower() != "identity"):
        _fail(415, "unsupported_content_type")
    body = bytearray()
    try:
        async with timeout(20):
            async for chunk in request.stream():
                if len(chunk) > MAX_BYTES - len(body):
                    _fail(413, "package_limit")
                body.extend(chunk)
    except (TimeoutError, ClientDisconnect):
        _fail(408, "incomplete_upload")
    return bytes(body)


def _inspect(db: Database, owner: int, content: bytes) -> tuple[dict, int, str | None]:
    package = validate_package(content)
    begin_read_snapshot(db)
    try:
        issue = categories_and_target(db, owner, package) or confirmation_blocker(package)
        return package["manifest"], package["format_version"], issue
    finally:
        db.rollback()


@router.put("/previews/{preview_id}", status_code=201)
async def upload_preview(preview_id: UUID4, request: Request, response: Response,
                         user: CurrentUser, db: Database) -> dict:
    request.state.auth_activity = None
    owner = user.id
    with _lock:
        if owner in _active_owners or not _upload_slots.acquire(blocking=False):
            _fail(429, "preview_busy")
        _active_owners.add(owner)
    try:
        key = (owner, str(preview_id))
        content = await _upload(request)
        digest = sha256(content).hexdigest()
        response.headers.update(_PRIVATE)
        prior = _cached(key, digest)
        if prior is not None:
            response.status_code = 200
            return prior
        try:
            manifest, version, reason = await run_in_threadpool(_inspect, db, owner, content)
        except InvalidPackage as exc:
            _fail(413 if exc.code == "package_limit" else 422, exc.code)
        preview = {
            "preview_id": str(preview_id), "status": "rejected" if reason else "validated", "file_sha256": digest,
            "data_sha256": manifest["data_sha256"], "format_version": version, "mode": "empty_account",
            "expires_at": utc_now() + _TTL, "counts": manifest["collections"],
            "warnings": [] if reason else [{"code": "restore_rehearsal_unavailable"}],
            "errors": [{"code": reason}] if reason else [],
        }
        with _lock:
            if len(_previews) >= _CACHE_LIMIT:
                _fail(429, "preview_capacity")
            if reason is None:
                if (sum(size for _, size in _files.values()) + len(content) > _FILE_BUDGET
                        or sum(key_owner == owner for key_owner, _ in _files) >= 2):
                    _fail(429, "preview_capacity")
                try:
                    file = TemporaryFile(mode="w+b")
                    try:
                        file.write(content)
                    except BaseException:
                        file.close()
                        raise
                except OSError:
                    _fail(503, "preview_unavailable")
                _files[key] = (file, len(content))
            _previews[key] = preview
        return preview
    finally:
        with _lock:
            _active_owners.remove(owner)
            _upload_slots.release()


@router.get("/previews/{preview_id}")
def get_preview(preview_id: UUID4, request: Request, response: Response, user: CurrentUser) -> dict:
    request.state.auth_activity = None
    preview = _cached((user.id, str(preview_id)))
    if preview is None:
        _fail(404, "preview_not_found")
    response.headers.update(_PRIVATE)
    return preview


@router.get("/operations/{operation_id}")
def get_import_operation(operation_id: UUID4, request: Request, response: Response,
                         user: CurrentUser, db: Database) -> dict:
    request.state.auth_activity = None
    receipt = committed_import(db, user.id, str(operation_id))
    if receipt is None:
        _fail(404, "operation_not_found")
    response.headers.update(_PRIVATE)
    return import_result(receipt)


def _replay(db: Session, owner: int, preview: str, data: ImportCommit) -> dict | None:
    receipt = committed_import(db, owner, str(data.operation_id))
    if receipt is None:
        return None
    if (receipt["preview_id"], receipt["file_sha256"]) != (preview, data.file_sha256):
        _fail(409, "operation_conflict")
    return import_result(receipt)


def _prepare(owner: int, preview: str, file_sha256: str) -> tuple[dict, dict]:
    key = owner, preview
    diagnosis = _cached(key, file_sha256)
    if diagnosis is None:
        _fail(404, "preview_not_found")
    if diagnosis["status"] != "validated":
        _fail(422, diagnosis["errors"][0]["code"])
    with _lock:
        artifact = _files.get(key)
        if artifact is None:
            _fail(410, "preview_expired")
        file, size = artifact
        file.seek(0)
        content = file.read(size + 1)
    if len(content) != size or sha256(content).hexdigest() != file_sha256:
        _fail(409, "preview_conflict")
    return diagnosis, validate_package(content)


def _rehearse(package: dict, preview: str, digest: str) -> None:
    engine = create_db_engine("sqlite:///:memory:")
    deadline = monotonic() + 60
    try:
        migrate(engine)
        with Session(engine) as db, immediate_transaction(db):
            driver = db.connection().connection.driver_connection
            driver.set_progress_handler(lambda: int(monotonic() > deadline), 1000)
            try:
                db.execute(text("INSERT INTO users (id,username,password_hash) VALUES (1,'rehearsal','unused')"))
                load_package(db, 1, preview, str(uuid4()), digest, package)
                if monotonic() > deadline:
                    _fail(503, "rehearsal_budget_exceeded")
            finally:
                driver.set_progress_handler(None, 0)
        with engine.connect() as db:
            if (db.exec_driver_sql("PRAGMA foreign_key_check").first()
                    or db.exec_driver_sql("PRAGMA integrity_check").scalar_one() != "ok"):
                raise InvalidPackage("rehearsal_integrity")
    finally:
        engine.dispose()


@router.post("/previews/{preview_id}/commit")
def commit_import(preview_id: UUID4, data: ImportCommit, request: Request, response: Response,
                  user: CurrentUser, db: Database) -> dict:
    request.state.auth_activity = None
    response.headers.update(_PRIVATE)
    owner, preview, operation = user.id, str(preview_id), str(data.operation_id)
    # Release the connection before validation and before acquiring the business write lock.
    prior = _replay(db, owner, preview, data)
    db.rollback()
    if prior is not None:
        return prior
    if not _upload_slots.acquire(blocking=False):
        _fail(429, "preview_busy")
    try:
        try:
            diagnosis, package = _prepare(owner, preview, data.file_sha256)
            _rehearse(package, preview, data.file_sha256)
        except HTTPException:
            with immediate_transaction(db, reset_read=True):
                prior = _replay(db, owner, preview, data)
                if prior is not None:
                    return prior
                raise
        with immediate_transaction(db, reset_read=True):
            prior = _replay(db, owner, preview, data)
            if prior is not None:
                return prior
            if diagnosis["expires_at"] <= utc_now():
                _fail(410, "preview_expired")
            duplicate = db.scalar(text("""SELECT operation_id FROM data_import_batches
                WHERE user_id=:owner AND format_version=:version AND data_sha256=:digest"""),
                {"owner": owner, "version": diagnosis["format_version"], "digest": diagnosis["data_sha256"]})
            if duplicate is not None:
                raise HTTPException(409, {"code": "already_imported", "operation_id": duplicate}, headers=_PRIVATE)
            started = monotonic()
            connection = db.connection()
            driver = connection.connection.driver_connection
            driver.set_progress_handler(lambda: int(monotonic() - started > 10), 1000)
            try:
                result = load_package(db, owner, preview, operation, data.file_sha256, package)
                if monotonic() - started > 10:
                    _fail(503, "import_busy")
            finally:
                driver.set_progress_handler(None, 0)
        return result
    except InvalidPackage as exc:
        status = 409 if exc.code in {"target_not_empty", "system_category_conflict"} else 422
        _fail(status, exc.code)
    except IntegrityError:
        _fail(422, "invalid_import_graph")
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
        _fail(422, "invalid_import_graph")
    except OperationalError as exc:
        raise HTTPException(503, {"code": "import_busy" if is_sqlite_busy(exc) else "import_unavailable"},
                            headers={**_PRIVATE, "Retry-After": "5"}) from None
    except (OSError, SQLAlchemyError):
        _fail(503, "import_unavailable")
    finally:
        _upload_slots.release()
