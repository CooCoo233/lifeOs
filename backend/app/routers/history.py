import logging
from collections.abc import Awaitable, Callable
from sqlite3 import SQLITE_BUSY, SQLITE_LOCKED

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.dependencies import CurrentUser, Database
from app.routers.common import (
    VALIDATION_ERROR_STATUS,
    handle_request_validation_error,
    validation_error_doc,
)
from app.schemas.common import ErrorResponse, WorkDate
from app.schemas.history_snapshot import HistorySnapshotCreate, HistorySnapshotResource
from app.services.history_snapshots import FutureSnapshotDate, SnapshotExists, create_snapshot, get_snapshot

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


router = APIRouter(
    prefix="/history/snapshots", tags=["history"], route_class=PrivateHistoryRoute,
    responses={
        401: {"model": ErrorResponse}, 500: {"model": ErrorResponse}, 503: {"model": ErrorResponse},
        VALIDATION_ERROR_STATUS: validation_error_doc(),
    },
)


def _storage_error(error: SQLAlchemyError | ValidationError) -> HTTPException:
    if isinstance(error, OperationalError):
        code = getattr(error.orig, "sqlite_errorcode", 0) or 0
        if (code & 0xFF) in {SQLITE_BUSY, SQLITE_LOCKED}:
            return HTTPException(status_code=503, detail="历史快照暂不可用，请稍后重试")
    _logger.error("历史快照存储失败（%s）。", type(error).__name__)
    return HTTPException(status_code=500, detail="无法处理历史快照")


@router.get("/{date}", response_model_exclude_none=True, responses={404: {"model": ErrorResponse}})
def read_snapshot(date: WorkDate, user: CurrentUser, db: Database) -> HistorySnapshotResource:
    """读取当前用户指定日期的快照。"""
    try:
        snapshot = get_snapshot(db, user.id, date)
    except (SQLAlchemyError, ValidationError) as error:
        raise _storage_error(error) from None
    if snapshot is None:
        raise HTTPException(status_code=404, detail="当天没有已保存的历史快照")
    return snapshot


@router.post(
    "", status_code=status.HTTP_201_CREATED, response_model_exclude_none=True,
    responses={409: {"model": ErrorResponse}},
)
def save_snapshot(data: HistorySnapshotCreate, user: CurrentUser, db: Database) -> HistorySnapshotResource:
    """为当前用户保存一次不可覆盖的工作日快照。"""
    try:
        return create_snapshot(db, user.id, data.date)
    except SnapshotExists:
        raise HTTPException(status_code=409, detail="当天已保存历史快照") from None
    except FutureSnapshotDate:
        raise HTTPException(status_code=422, detail="不能为未来日期保存历史快照") from None
    except (SQLAlchemyError, ValidationError) as error:
        raise _storage_error(error) from None
