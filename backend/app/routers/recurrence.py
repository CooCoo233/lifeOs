"""Authenticated recurring template endpoints and a daily backend generator."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Response
from starlette.concurrency import run_in_threadpool

from app.db import database
from app.services.create_idempotency import CREATE_RESPONSES, CreateKey, create_v2
from app.dependencies import CurrentUser, Database, no_store
from app.schemas.recurrence import GenerateOccurrences, TemplateCreate, TemplateEdit, TemplateResource
from app.core.business_time import business_day, utc_now
from app.services.recurring_tasks import (
    build_create_template, build_generate_occurrences, edit_template, generate_due_templates, get_template,
    list_occurrences, list_templates, trash_template,
)


logger = logging.getLogger(__name__)


async def _generate_daily() -> None:
    generated_day = None
    while True:
        await asyncio.sleep(60)
        now = utc_now()
        day = business_day(now)
        if day != generated_day:
            try:
                await run_in_threadpool(generate_due_templates, database.SessionLocal, now)
            except Exception as error:
                logger.error("周期任务自动生成失败（%s）", type(error).__name__)
            else:
                generated_day = day


@asynccontextmanager
async def _schedule(_app: FastAPI) -> AsyncIterator[None]:
    worker = asyncio.create_task(_generate_daily())
    try:
        yield
    finally:
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)


router = APIRouter(prefix="/v2", dependencies=[Depends(no_store)], lifespan=_schedule)


@router.get("/task-templates",response_model=list[TemplateResource])
def get_task_templates(user: CurrentUser, db: Database) -> list[dict]:
    return list_templates(db, user.id)


@router.get("/task-templates/{template_id}",response_model=TemplateResource)
def get_task_template(template_id: str,user: CurrentUser,db: Database) -> dict:
    return get_template(db,user.id,template_id)


@router.post("/task-templates",status_code=201,response_model=TemplateResource, responses=CREATE_RESPONSES)
def post_task_template(data: TemplateCreate, user: CurrentUser, db: Database, keys: CreateKey = None) -> dict:
    return create_v2(db, user.id, keys, "task-templates", data.model_dump(mode="json"),
                     lambda: build_create_template(db, user.id, data), TemplateResource)


@router.patch("/task-templates/{template_id}")
def patch_task_template(template_id: str, data: TemplateEdit, user: CurrentUser, db: Database) -> dict:
    return edit_template(db, user.id, template_id, data)


@router.delete("/task-templates/{template_id}", status_code=204)
def delete_task_template(template_id: str, user: CurrentUser, db: Database) -> Response:
    trash_template(db, user.id, template_id)
    return Response(status_code=204)


@router.get("/task-templates/{template_id}/occurrences")
def get_task_occurrences(template_id: str, user: CurrentUser, db: Database) -> list[dict]:
    return list_occurrences(db, user.id, template_id)


@router.post("/task-templates/{template_id}/occurrences", responses=CREATE_RESPONSES)
def post_task_occurrences(template_id: str, user: CurrentUser, db: Database,
                          data: GenerateOccurrences | None = None, keys: CreateKey = None) -> dict:
    options = data or GenerateOccurrences()
    return create_v2(db, user.id, keys, f"task-templates/{template_id}/occurrences", options.model_dump(mode="json"),
                     lambda: build_generate_occurrences(db, user.id, template_id, options), status=200)
