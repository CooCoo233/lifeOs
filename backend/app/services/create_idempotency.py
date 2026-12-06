"""在同一 SQLite 事务内创建资源并保存可重放的响应。"""

import hashlib
import json
import logging
import re
from collections.abc import Callable
from time import time_ns
from typing import Annotated, Literal, TypeVar

from fastapi import Header, HTTPException, Response
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel
from sqlalchemy import select, tuple_, update
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.create_idempotency import CreateIdempotency
from app.db.transactions import immediate_transaction, is_sqlite_busy
from app.services.transactions import api_write

logger = logging.getLogger(__name__)
CreateKey = Annotated[list[str] | None, Header(alias="Idempotency-Key")]
Operation = Literal["habits.create", "plans.create", "tasks.create"]
Resource = TypeVar("Resource", bound=BaseModel)
REPLAY_WINDOW_US = 24 * 60 * 60 * 1_000_000
MAX_PRUNE_BATCH = 500
_KEY_FORMAT = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
_NO_STORE = {"Cache-Control": "no-store"}
CREATE_RESPONSES = {
    409: {"description": "幂等键已绑定其他创建内容"},
    410: {"description": "幂等键已过期"},
    503: {"description": "SQLite 暂时无法取得写锁，可使用原键重试"},
}


def _now_us() -> int:
    return time_ns() // 1_000


def create_resource(
    db: Session, user_id: int, operation: Operation, keys: list[str] | None,
    payload: dict, build: Callable[[], Resource], *, exclude_none: bool = False,
) -> Resource | Response:
    """无 Idempotency-Key 时直接创建并返回资源；带键时首发和重放使用同一份 JSON。"""
    if keys is None:
        legacy = build()
        db.commit()
        return legacy
    return _keyed_create(db, user_id, operation, keys, payload,
                         lambda: build().model_dump_json(by_alias=True, exclude_none=exclude_none), 201)


def create_v2(db: Session, user_id: int, keys: list[str] | None, route: str, payload: dict,
              build: Callable[[], BaseModel | dict], response_model: type[BaseModel] | None = None, *,
              status: int = 201, legacy_payload: dict | None = None) -> BaseModel | dict | Response:
    """Bind the normalized inputs and parent path before resolving server-side defaults."""
    if keys is None:
        with api_write(db):
            return build()

    def serialize() -> str:
        value = jsonable_encoder(build())
        if response_model is not None:
            return response_model.model_validate(value).model_dump_json(by_alias=True)
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    legacy_request = {"route": route, "body": legacy_payload} if legacy_payload is not None else None
    return _keyed_create(db, user_id, "v2.create", keys, {"route": route, "body": payload}, serialize, status,
                         legacy_request=legacy_request)


def _fingerprint(version: str, operation: str, payload: dict) -> str:
    canonical = json.dumps([version, operation, payload], ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _keyed_create(db: Session, user_id: int, operation: str, keys: list[str], payload: dict,
                  serialize: Callable[[], str], status: int, *, legacy_request: dict | None = None) -> Response:
    if len(keys) != 1 or _KEY_FORMAT.fullmatch(keys[0]) is None:
        raise HTTPException(422, "Idempotency-Key 必须是单个小写 UUIDv4", headers=_NO_STORE)
    key = keys[0]
    # Fingerprint evolution: a keyed v2 create also matches the earlier digest, so a
    # retry of the same key still hits the stored row after payload normalization.
    fingerprint = _fingerprint("v2" if legacy_request is not None else "v1", operation, payload)
    replay_fingerprints = {fingerprint}
    if legacy_request is not None:
        replay_fingerprints.add(_fingerprint("v1", operation, legacy_request))

    try:
        with immediate_transaction(db, reset_read=True):
            now = _now_us()
            saved = db.get(CreateIdempotency, (user_id, operation, key))
            if saved is not None:
                if saved.response_json is None or saved.expires_at <= now:
                    raise HTTPException(410, "幂等键已过期", headers=_NO_STORE)
                if saved.request_sha256 not in replay_fingerprints:
                    raise HTTPException(409, "幂等键已用于不同的创建请求", headers=_NO_STORE)
                body, result = saved.response_json, "replayed"
            else:
                body = serialize()
                db.add(CreateIdempotency(
                    user_id=user_id, operation=operation, key=key, request_sha256=fingerprint,
                    response_json=body, expires_at=_now_us() + REPLAY_WINDOW_US,
                ))
                db.flush()
                result = "created"
    except (SQLAlchemyError, ValueError) as exc:
        if isinstance(exc, OperationalError) and is_sqlite_busy(exc):
            raise HTTPException(503, "数据库暂时繁忙，请使用原幂等键重试",
                                headers={**_NO_STORE, "Retry-After": "1"}) from None
        logger.error("创建事务失败（%s）", type(exc).__name__)
        raise HTTPException(500, "暂时无法完成创建", headers=_NO_STORE) from None

    return Response(body, status_code=status, media_type="application/json",
                    headers={**_NO_STORE, "Idempotency-Status": result})


def read_v2_receipt(db: Session, user_id: int, key: str) -> Response:
    saved = db.get(CreateIdempotency, (user_id, "v2.create", key))
    if saved is None:
        raise HTTPException(404, "创建收据不存在", headers=_NO_STORE)
    if saved.response_json is None or saved.expires_at <= _now_us():
        raise HTTPException(410, "幂等键已过期", headers=_NO_STORE)
    return Response(saved.response_json, media_type="application/json", headers=_NO_STORE)


def prune_expired(db: Session, limit: int = MAX_PRUNE_BATCH) -> int:
    """在一笔短事务中清除最多一批过期载荷，保留复合主键标记。"""
    if not 1 <= limit <= MAX_PRUNE_BATCH:
        raise ValueError("清理批次必须在 1 至 500 条之间")
    table = CreateIdempotency.__table__
    cols = table.c
    with immediate_transaction(db):
        targets = (
            select(cols.user_id, cols.operation, cols.key)
            .where(cols.response_json.is_not(None), cols.expires_at <= _now_us())
            .order_by(cols.expires_at, cols.user_id, cols.operation, cols.key).limit(limit)
        )
        result = db.execute(
            update(table).where(tuple_(cols.user_id, cols.operation, cols.key).in_(targets))
            .values(request_sha256=None, response_json=None)
        )
    return result.rowcount
