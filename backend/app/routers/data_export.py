"""Download an authenticated account's private, portable data package."""

import logging
from asyncio import timeout
from sqlite3 import Error as SQLiteError
from tempfile import TemporaryFile
from threading import BoundedSemaphore
from typing import BinaryIO

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from app.dependencies import CurrentUser, Database
from app.schemas.data_export import ExportErrorResponse, ExportPackage
from app.services.data_export import ExportLimit, build_export
from app.services.export_history import InvalidExportData

router = APIRouter(prefix="/v2", tags=["data"])
_logger = logging.getLogger(__name__)
_slots = BoundedSemaphore(2)
_PRIVATE = {"Cache-Control": "no-store"}
_DOWNLOAD_SECONDS = 60


class _Download(StreamingResponse):
    def __init__(self, file: BinaryIO, size: int, version: int) -> None:
        self.file = file
        super().__init__(iter(lambda: file.read(64 * 1024), b""), media_type="application/json",
                         headers={**_PRIVATE, "Content-Length": str(size),
                                  "Content-Disposition": f'attachment; filename="lifeos-user-data-v{version}.json"'})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            async with timeout(_DOWNLOAD_SECONDS):
                await super().__call__(scope, receive, send)
        finally:
            try:
                self.file.close()
            finally:
                _slots.release()


@router.get("/data-export", response_class=StreamingResponse, responses={
    200: {"model": ExportPackage,
          "description": "版本化的 UTF-8 账号数据包"},
    401: {"description": "需要有效 Bearer 认证"},
    409: {"model": ExportErrorResponse, "description": "资料不符合导出约束"},
    413: {"model": ExportErrorResponse, "description": "资料超过导出预算"},
    503: {"model": ExportErrorResponse, "description": "导出暂不可用"},
})
def download_data(request: Request, user: CurrentUser, db: Database) -> StreamingResponse:
    # Authentication still verifies the session. This endpoint must not update its activity.
    request.state.auth_activity = None
    if not _slots.acquire(blocking=False):
        raise HTTPException(503, {"code": "export_busy", "message": "导出并发数已达上限"},
                            headers={**_PRIVATE, "Retry-After": "5"})
    file = None
    download = None
    try:
        file = TemporaryFile(mode="w+b")
        download = _Download(file, *build_export(db, user.id, file))
        return download
    except ExportLimit:
        raise HTTPException(413, {"code": "export_limit", "message": "数据超过导出资源上限"},
                            headers=_PRIVATE) from None
    except InvalidExportData:
        raise HTTPException(409, {"code": "export_invalid_data", "message": "数据无法安全导出"},
                            headers=_PRIVATE) from None
    except (OSError, SQLAlchemyError, SQLiteError) as exc:
        _logger.warning("导出暂不可用 error_type=%s", type(exc).__name__)
        raise HTTPException(503, {"code": "export_unavailable", "message": "暂时无法生成导出"},
                            headers={**_PRIVATE, "Retry-After": "5"}) from None
    finally:
        if download is None:
            try:
                if file is not None:
                    file.close()
            finally:
                _slots.release()
