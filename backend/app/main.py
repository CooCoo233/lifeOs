import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.db.database import check_db
from app.routers.api import router as api_router
from app.routers.common import handle_request_validation_error
from app.services.auth_sessions import record_activity

_logger = logging.getLogger(__name__)


class AuthResponseMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_response(message: Message) -> None:
            if message["type"] == "http.response.start":
                if scope["path"].startswith("/api/auth/"):
                    MutableHeaders(scope=message)["Cache-Control"] = "no-store"
                activity = scope.get("state", {}).get("auth_activity")
                if activity is not None and 200 <= message["status"] < 300:
                    try:
                        await run_in_threadpool(record_activity, *activity)
                    except SQLAlchemyError:
                        # 已完成的业务写入不能因记录活动失败而变成可重试的业务错误。
                        _logger.warning("无法更新认证会话活动时间。")
            await send(message)

        await self.app(scope, receive, send_response)

@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    check_db()
    yield


def read_root() -> dict[str, str]:
    return {"message": "Hello LifeOS"}


def create_app() -> FastAPI:
    """构建应用，启动时只检查数据库版本。"""
    application = FastAPI(lifespan=lifespan)
    application.add_middleware(AuthResponseMiddleware)
    application.include_router(api_router)
    application.add_exception_handler(RequestValidationError, handle_request_validation_error)
    application.add_api_route("/", read_root, methods=["GET"])
    return application


app = create_app()
