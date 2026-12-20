import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.exc import SQLAlchemyError

from app.dependencies import CurrentUser, Database, no_store
from app.routers.common import VALIDATION_ERROR_STATUS, validation_error_doc
from app.schemas.common import ErrorResponse
from app.schemas.health import HealthResponse, HealthSyncResponse
from app.services.health import HealthRateLimited, HealthSyncError, get_health, sync_health

_logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/me/health", tags=["health"], dependencies=[Depends(no_store)],
    responses={401: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)

_SYNC_MESSAGES = {
    "not_configured": (409, "Intervals 健康同步尚未配置"),
    "auth_failed": (502, "Intervals 授权已失效，请更新后端密钥"),
    "network_error": (502, "暂时无法连接 Intervals，请稍后重试"),
    "upstream_error": (502, "Intervals 暂时无法提供健康数据"),
    "invalid_response": (502, "Intervals 返回的健康数据无效"),
}


@router.get("", responses={VALIDATION_ERROR_STATUS: validation_error_doc()})
def read_health(
    user: CurrentUser,
    db: Database,
    days: Annotated[int, Query(ge=1, le=90)] = 30,
) -> HealthResponse:
    """读取当前用户最近的健康数据与同步状态。"""
    try:
        return get_health(db, user.id, days)
    except SQLAlchemyError as error:
        _logger.error("健康数据读取失败（%s）。", type(error).__name__)
        raise HTTPException(status_code=500, detail="无法读取健康数据") from None


@router.post("/sync", responses={
    409: {"model": ErrorResponse},
    429: {"model": ErrorResponse},
    502: {"model": ErrorResponse},
})
def sync_health_now(user: CurrentUser, db: Database, response: Response) -> HealthSyncResponse:
    """手动同步当前用户最近七天健康数据。"""
    try:
        return sync_health(db, user.id)
    except HealthRateLimited as error:
        response.headers["Retry-After"] = str(error.retry_after_seconds)
        raise HTTPException(
            status_code=429,
            detail="健康同步太频繁，请稍后再试",
            headers={"Retry-After": str(error.retry_after_seconds)},
        ) from None
    except HealthSyncError as error:
        status_code, detail = _SYNC_MESSAGES[error.code]
        raise HTTPException(status_code=status_code, detail=detail) from None
    except SQLAlchemyError as error:
        _logger.error("健康同步存储失败（%s）。", type(error).__name__)
        raise HTTPException(status_code=500, detail="无法保存健康数据") from None
