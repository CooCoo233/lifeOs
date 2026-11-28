from datetime import date

from fastapi import HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from app.schemas.common import ErrorResponse

VALIDATION_ERROR_STATUS = status.HTTP_422_UNPROCESSABLE_CONTENT
_DEFAULT_VALIDATION_DETAIL = "请求参数无效"


def validation_error_doc(
    description: str = _DEFAULT_VALIDATION_DETAIL,
) -> dict[str, str | type[ErrorResponse]]:
    """声明 422 响应的模型和可公开的校验提示。"""
    return {"model": ErrorResponse, "description": description}


PRIVATE_API_RESPONSES = {
    401: {"model": ErrorResponse, "description": "需要有效的 Bearer 凭据"},
    VALIDATION_ERROR_STATUS: validation_error_doc(),
}

CONDITIONAL_WRITE_RESPONSES = {
    404: {"model": ErrorResponse, "description": "资源不存在或不属于当前账号"},
    409: {"model": ErrorResponse, "description": "资源版本、状态或引用冲突"},
    503: {"model": ErrorResponse, "description": "数据库暂时繁忙"},
}


async def handle_request_validation_error(
    request: Request, _error: RequestValidationError,
) -> JSONResponse:
    """使用静态提示返回 422，避免回显请求中的密码或其他输入。"""
    route = request.scope.get("route")
    detail = _DEFAULT_VALIDATION_DETAIL
    if isinstance(route, APIRoute):
        detail = route.responses.get(VALIDATION_ERROR_STATUS, {}).get("description", detail)
    return JSONResponse(status_code=VALIDATION_ERROR_STATUS, content={"detail": detail})


def require_date_order(start_date: date, end_date: date) -> None:
    """起止日期允许相同，开始日期不能晚于结束日期。"""
    if start_date > end_date:
        raise HTTPException(
            status_code=VALIDATION_ERROR_STATUS,
            detail="开始日期不能晚于结束日期",
        )
