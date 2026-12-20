import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from sqlite3 import Error as SQLiteError
from uuid import uuid4

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.datastructures import MutableHeaders
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import ENVIRONMENT
from app.core.auth_admission import AuthAdmissionMiddleware
from app.db.database import check_db
from app.routers.api import router as api_router
from app.routers.common import handle_request_validation_error
from app.services.auth_sessions import record_activity
from app.services.health_scheduler import HealthSyncScheduler

_logger = logging.getLogger(__name__)


class DatabaseErrorMiddleware:
    """处理未被业务层映射的存储错误，阻止 ASGI 服务记录原异常链。"""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def track_response(message: Message) -> None:
            nonlocal started
            await send(message)
            if message["type"] == "http.response.start":
                started = True

        try:
            await self.app(scope, receive, track_response)
        except (SQLAlchemyError, SQLiteError) as error:
            operation = getattr(scope.get("route"), "name", "unmatched")
            _logger.error("数据库请求失败 operation=%s error_type=%s event_id=%s",
                          operation, type(error).__name__, uuid4().hex)
            if started:
                raise RuntimeError("响应开始后发生数据库错误") from None
            await PlainTextResponse("Internal Server Error", status_code=500)(scope, receive, send)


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
                    except (SQLAlchemyError, SQLiteError) as error:
                        # 已完成的业务写入不能因记录活动失败而变成可重试的业务错误。
                        _logger.warning("无法更新认证会话活动时间（%s）。", type(error).__name__)
            await send(message)

        await self.app(scope, receive, send_response)

@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    try:
        check_db()
    except (SQLAlchemyError, SQLiteError) as error:
        _logger.error("数据库启动检查失败（%s）。", type(error).__name__)
        raise RuntimeError("数据库启动检查失败") from None
    # 健康定时同步：启动拉一次，之后每 2 小时；未配置密钥时静默跳过。
    stop = asyncio.Event()
    task = asyncio.create_task(HealthSyncScheduler().run_forever(stop))
    try:
        yield
    finally:
        stop.set()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


def read_root() -> dict[str, str]:
    return {"message": "Hello LifeOS"}


def create_app() -> FastAPI:
    """构建应用，启动时只检查数据库版本。"""
    application = FastAPI(lifespan=lifespan)
    application.add_middleware(DatabaseErrorMiddleware)
    application.add_middleware(AuthAdmissionMiddleware, production=ENVIRONMENT == "production")
    application.add_middleware(AuthResponseMiddleware)
    application.include_router(api_router)
    application.add_exception_handler(RequestValidationError, handle_request_validation_error)
    application.add_api_route("/", read_root, methods=["GET"])
    return application


app = create_app()
