import logging
from sqlite3 import SQLITE_BUSY, SQLITE_LOCKED

from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.dependencies import CurrentUser, Database, no_store
from app.routers.common import VALIDATION_ERROR_STATUS, validation_error_doc
from app.schemas.common import ErrorResponse
from app.schemas.preferences import PreferencesResponse, PreferencesUpdate
from app.services.preferences import get_preferences, update_preferences

_logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/me/preferences", tags=["preferences"], dependencies=[Depends(no_store)],
    responses={
        401: {"model": ErrorResponse}, 500: {"model": ErrorResponse}, 503: {"model": ErrorResponse},
    },
)


def _storage_error(error: SQLAlchemyError | ValidationError) -> HTTPException:
    if isinstance(error, OperationalError):
        code = getattr(error.orig, "sqlite_errorcode", 0) or 0
        if (code & 0xFF) in {SQLITE_BUSY, SQLITE_LOCKED}:
            return HTTPException(status_code=503, detail="用户偏好暂不可用，请稍后重试")
    _logger.error("用户偏好存储失败（%s）。", type(error).__name__)
    return HTTPException(status_code=500, detail="无法处理用户偏好")


@router.get("")
def read_preferences(user: CurrentUser, db: Database) -> PreferencesResponse:
    """读取当前用户的周起始日偏好。"""
    try:
        return get_preferences(db, user.id)
    except (SQLAlchemyError, ValidationError) as error:
        raise _storage_error(error) from None


@router.patch("", responses={VALIDATION_ERROR_STATUS: validation_error_doc()})
def save_preferences(data: PreferencesUpdate, user: CurrentUser, db: Database) -> PreferencesResponse:
    """保存当前用户的周起始日偏好。"""
    try:
        return update_preferences(db, user.id, data.week_start)
    except (SQLAlchemyError, ValidationError) as error:
        raise _storage_error(error) from None
