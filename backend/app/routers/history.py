import logging
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.services.create_idempotency import CREATE_RESPONSES, CreateKey, create_v2
from app.db.transactions import is_sqlite_busy
from app.dependencies import CurrentUser, Database
from app.routers.common import (
    VALIDATION_ERROR_STATUS,
    handle_request_validation_error,
    validation_error_doc,
)
from app.schemas.common import ErrorResponse, WorkDate
from app.schemas.history_snapshot import (
    HistorySnapshotCreate, HistorySnapshotResource, HistorySnapshotResourceV2, HistorySnapshotResourceV3,
)
from app.services.history_snapshots import (
    FutureSnapshotDate, SnapshotExists, SnapshotNeedsUpgrade, SnapshotResource, SnapshotVersion,
    build_snapshot, create_snapshot, get_snapshot,
)

_logger = logging.getLogger(__name__)


class PrivateHistoryRoute(APIRoute):
    """对快照的成功、校验和业务错误统一禁用 HTTP 缓存。"""

    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                response = await handler(request)
            except RequestValidationError as error:
                response = await handle_request_validation_error(request, error)
            except HTTPException as error:
                error.headers = {**(error.headers or {}), "Cache-Control": "no-store"}
                raise
            response.headers["Cache-Control"] = "no-store"
            return response

        return handle


_RESPONSES = {
    401: {"model": ErrorResponse}, 500: {"model": ErrorResponse}, 503: {"model": ErrorResponse},
    VALIDATION_ERROR_STATUS: validation_error_doc(),
}
_READ_ERRORS = {404: {"model": ErrorResponse}, 406: {"model": ErrorResponse}}
_SAVE_ERRORS = {406: {"model": ErrorResponse}, 409: {"model": ErrorResponse}}
router = APIRouter(prefix="/history/snapshots", tags=["history"], route_class=PrivateHistoryRoute, responses=_RESPONSES)
router_v2 = APIRouter(prefix="/v2/history/snapshots", tags=["history"], route_class=PrivateHistoryRoute,
                      responses=_RESPONSES)
router_v3 = APIRouter(prefix="/v3/history/snapshots", tags=["history"], route_class=PrivateHistoryRoute,
                      responses=_RESPONSES)


def _storage_error(error: SQLAlchemyError | ValidationError) -> HTTPException:
    if isinstance(error, OperationalError) and is_sqlite_busy(error):
        return HTTPException(status_code=503, detail="历史快照暂不可用，请稍后重试")
    _logger.error("历史快照存储失败（%s）。", type(error).__name__)
    return HTTPException(status_code=500, detail="无法处理历史快照")


def _response(snapshot: SnapshotResource, status_code: int = 200) -> SnapshotResource | JSONResponse:
    if isinstance(snapshot, (HistorySnapshotResourceV2, HistorySnapshotResourceV3)):
        return JSONResponse(snapshot.model_dump(mode="json", by_alias=True), status_code=status_code)
    return snapshot


def _read_snapshot(date: WorkDate, user: CurrentUser, db: Database, version: SnapshotVersion) -> SnapshotResource | Response:
    try:
        snapshot = get_snapshot(db, user.id, date, version)
    except SnapshotNeedsUpgrade:
        raise HTTPException(406, "此历史快照需要新版客户端读取") from None
    except (SQLAlchemyError, ValidationError) as error:
        raise _storage_error(error) from None
    if snapshot is None:
        raise HTTPException(status_code=404, detail="当天没有已保存的历史快照")
    return _response(snapshot)


def _save_snapshot(
    data: HistorySnapshotCreate, user: CurrentUser, db: Database, version: SnapshotVersion, keys: list[str] | None = None,
) -> SnapshotResource | Response:
    try:
        if keys is not None:
            owner = user.id
            return create_v2(db, owner, keys, "history/snapshots", data.model_dump(mode="json"),
                             lambda: build_snapshot(db, owner, data.date, version), HistorySnapshotResourceV2)
        snapshot = create_snapshot(db, user.id, data.date, version)
        return _response(snapshot, status.HTTP_201_CREATED)
    except SnapshotNeedsUpgrade:
        raise HTTPException(406, "此日期需要新版客户端保存快照") from None
    except SnapshotExists:
        raise HTTPException(status_code=409, detail="当天已保存历史快照") from None
    except FutureSnapshotDate:
        raise HTTPException(status_code=422, detail="不能为未来日期保存历史快照") from None
    except (SQLAlchemyError, ValidationError) as error:
        raise _storage_error(error) from None


@router.get("/{date}", response_model=HistorySnapshotResource, response_model_exclude_none=True, responses=_READ_ERRORS)
def read_snapshot(date: WorkDate, user: CurrentUser, db: Database) -> SnapshotResource | Response:
    """现行默认历史入口：读取冻结 v1 正文，或较新快照里一并保存的 v1 投影。"""
    return _read_snapshot(date, user, db, 1)


@router.post("", status_code=201, response_model=HistorySnapshotResource, response_model_exclude_none=True,
             responses=_SAVE_ERRORS)
def save_snapshot(data: HistorySnapshotCreate, user: CurrentUser, db: Database) -> SnapshotResource | Response:
    """按旧到期日口径保存 v1。"""
    return _save_snapshot(data, user, db, 1)


@router_v2.get("/{date}", response_model=SnapshotResource, response_model_exclude_none=True, responses=_READ_ERRORS)
def read_snapshot_v2(date: WorkDate, user: CurrentUser, db: Database) -> SnapshotResource | Response:
    """按已保存版本读取冻结正文。"""
    return _read_snapshot(date, user, db, 2)


@router_v2.post("", status_code=201, response_model=HistorySnapshotResourceV2, responses={**CREATE_RESPONSES, **_SAVE_ERRORS})
def save_snapshot_v2(data: HistorySnapshotCreate, user: CurrentUser, db: Database, keys: CreateKey = None) -> SnapshotResource | Response:
    """使用独立 Task 状态和日期保存 v2。"""
    return _save_snapshot(data, user, db, 2, keys)


@router_v3.get("/{date}",response_model=SnapshotResource,response_model_exclude_none=True,responses=_READ_ERRORS)
def read_snapshot_v3(date: WorkDate, user: CurrentUser, db: Database) -> SnapshotResource | Response:
    return _read_snapshot(date,user,db,3)


@router_v3.post("",status_code=201,response_model=HistorySnapshotResourceV3,responses=_SAVE_ERRORS)
def save_snapshot_v3(data: HistorySnapshotCreate, user: CurrentUser, db: Database) -> SnapshotResource | Response:
    return _save_snapshot(data,user,db,3)
