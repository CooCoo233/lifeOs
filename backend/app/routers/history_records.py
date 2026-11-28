"""The live History timeline and source-independent progress snapshots."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response

from app.services.create_idempotency import CREATE_RESPONSES, CreateKey, create_v2
from app.dependencies import CurrentUser, Database, no_store
from app.routers.common import PRIVATE_API_RESPONSES
from app.schemas.common import WorkDate
from app.schemas.history_v14 import (
    ArrangementCreate, ArrangementEdit, ArrangementResource, DailySummaryResource, EdgeResource,
    HistoryEventsResource, PlanTaskUpdate, ProgressResource, ProgressSnapshotResource,
)
from app.services import history_relationships as relations, progress_history as snapshots
from app.services.daily_history import read_daily
from app.db.transactions import begin_read_snapshot
from app.services.history_timeline import read_events
from app.services.core_api import active


router = APIRouter(prefix="/v2",dependencies=[Depends(no_store)],responses=PRIVATE_API_RESPONSES)


@router.get("/daily-summary",response_model=DailySummaryResource)
def daily_summary(date: WorkDate,user: CurrentUser,db: Database) -> dict:
    begin_read_snapshot(db)
    return read_daily(db,user.id,date)


@router.get("/history/events",response_model=HistoryEventsResource)
def history_events(start_date: WorkDate, end_date: WorkDate, user: CurrentUser, db: Database,
                   subject_kind: str | None = None, event_type: str | None = None,
                   cursor: Annotated[str | None,Query(max_length=512)] = None,
                   limit: Annotated[int,Query(ge=1,le=100)] = 50) -> dict:
    return read_events(db,user.id,start_date,end_date,subject_kind,event_type,cursor,limit)


@router.get("/{collection}/{key}/progress",response_model=ProgressResource)
def current_progress(collection: Literal["goals","plans"], key: str, user: CurrentUser, db: Database) -> dict:
    begin_read_snapshot(db)
    return snapshots.progress(db,user.id,"goal" if collection=="goals" else "plan",key)


@router.get("/{collection}/{key}/progress-snapshots",response_model=list[ProgressSnapshotResource])
def frozen_progress(collection: Literal["goals","plans"], key: str, user: CurrentUser, db: Database,
                    period: Literal["day","week","month"]="day", start_date: WorkDate | None = None,
                    end_date: WorkDate | None = None) -> list[dict]:
    return snapshots.read_progress(db,user.id,"goal" if collection=="goals" else "plan",key,period,start_date,end_date)


@router.post("/{collection}/{key}/progress-snapshots",status_code=201,response_model=ProgressSnapshotResource, responses=CREATE_RESPONSES)
def save_progress(collection: Literal["goals","plans"], key: str, user: CurrentUser, db: Database, keys: CreateKey = None) -> dict:
    kind = "goal" if collection == "goals" else "plan"
    return create_v2(db, user.id, keys, f"{collection}/{key}/progress-snapshots", {},
                     lambda: snapshots.build_capture(db, user.id, kind, key), ProgressSnapshotResource)


@router.put("/plans/{plan_id}/tasks/{task_id}",status_code=204)
def link_plan_task(plan_id: str, task_id: str, data: PlanTaskUpdate, user: CurrentUser, db: Database) -> Response:
    relations.change_edge(db,user.id,"plans",plan_id,"tasks",task_id,linked=True,
                          **data.model_dump(exclude_unset=True))
    return Response(status_code=204)


@router.put("/{collection}/{key}/{target}/{target_id}",status_code=204)
def link_history_edge(collection: Literal["goals","milestones"], key: str,
                      target: Literal["plans","tasks","habits"], target_id: str,
                      user: CurrentUser, db: Database) -> Response:
    relations.change_edge(db,user.id,collection,key,target,target_id,linked=True)
    return Response(status_code=204)


@router.delete("/{collection}/{key}/{target}/{target_id}",status_code=204)
def unlink_history_edge(collection: Literal["plans","goals","milestones"], key: str,
                        target: Literal["plans","tasks","habits"], target_id: str,
                        user: CurrentUser, db: Database) -> Response:
    relations.change_edge(db,user.id,collection,key,target,target_id,linked=False)
    return Response(status_code=204)


@router.get("/arrangements",response_model=list[ArrangementResource])
def list_arrangements(date: WorkDate, user: CurrentUser, db: Database) -> list[dict]:
    return relations.arrangements(db,user.id,date.isoformat())


@router.post("/arrangements",status_code=201,response_model=ArrangementResource, responses=CREATE_RESPONSES)
def post_arrangement(data: ArrangementCreate,user: CurrentUser,db: Database, keys: CreateKey = None) -> dict:
    return create_v2(db, user.id, keys, "arrangements", data.model_dump(mode="json"),
                     lambda: relations.build_create_arrangement(db, user.id, data), ArrangementResource)


@router.patch("/arrangements/{key}",response_model=ArrangementResource)
def patch_arrangement(key: str,data: ArrangementEdit,user: CurrentUser,db: Database) -> dict:
    return relations.edit_arrangement(db,user.id,key,data)


@router.get("/arrangements/{key}",response_model=ArrangementResource)
def get_arrangement(key: str,user: CurrentUser,db: Database) -> dict:
    return relations.arrangement_resource(active(db,user.id,"arrangements",key))


edge_reader = APIRouter(prefix="/v2",dependencies=[Depends(no_store)],responses=PRIVATE_API_RESPONSES)


@edge_reader.get("/{collection}/{key}/{target}",response_model=list[EdgeResource],response_model_exclude_unset=True)
def current_edges(collection: Literal["goals","plans","milestones"],key: str,
                  target: Literal["plans","tasks","habits"],user: CurrentUser,db: Database) -> list[dict]:
    begin_read_snapshot(db)
    return relations.list_edges(db,user.id,collection,key,target)
