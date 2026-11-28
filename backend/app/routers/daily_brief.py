import logging
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import AUTH_TRUSTED_ORIGINS
from app.dependencies import CurrentUser, Database
from app.routers.common import VALIDATION_ERROR_STATUS, handle_request_validation_error, validation_error_doc
from app.schemas.common import ErrorResponse
from app.schemas.daily_brief import DailyBriefResource, DailyBriefRetry
from app.services.daily_brief import SHANGHAI, DailyBriefService
from app.services.daily_brief_sources import BriefProviders, get_brief_providers

_logger = logging.getLogger(__name__)
Providers = Annotated[BriefProviders, Depends(get_brief_providers)]


class DailyBriefRoute(APIRoute):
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
            except (SQLAlchemyError, ValidationError) as error:
                _logger.error("每日简报存储失败（%s）", type(error).__name__)
                raise HTTPException(
                    status_code=500, detail="无法处理每日简报", headers={"Cache-Control": "no-store"},
                ) from None
            response.headers["Cache-Control"] = "no-store"
            return response

        return handle


router = APIRouter(
    prefix="/daily-brief", tags=["daily-brief"], route_class=DailyBriefRoute,
    responses={401: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)


@router.get("", response_model=DailyBriefResource)
def get_daily_brief(_user: CurrentUser, db: Database) -> DailyBriefResource:
    """读取北京时间当日简报，不初始化任何供方，也不申领。"""
    return DailyBriefService(BriefProviders()).read(db)


@router.post("/retry", response_model=DailyBriefResource, responses={
    202: {"model": DailyBriefResource}, 403: {"model": ErrorResponse},
    VALIDATION_ERROR_STATUS: validation_error_doc(),
})
def retry_daily_brief(
    _user: CurrentUser, db: Database, providers: Providers, request: Request, response: Response,
    _data: DailyBriefRetry | None = None,
) -> DailyBriefResource:
    """共享同一天的一次手动采集机会。"""
    origins = request.headers.getlist("origin")
    if origins and (len(origins) != 1 or origins[0] not in AUTH_TRUSTED_ORIGINS):
        raise HTTPException(status_code=403, detail="请求来源不受信任")
    # 没有选择日期/来源的查询参数或请求字段。
    if request.query_params:
        raise HTTPException(status_code=422, detail="手动采集不接受查询参数")
    result = DailyBriefService(providers).collect(db, "manual")
    if result.status == "pending" and result.server_time.astimezone(SHANGHAI).hour >= 6:
        response.status_code = 202
    return result
