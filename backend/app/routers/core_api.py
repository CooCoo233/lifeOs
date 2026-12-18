"""Authenticated V2 planning resources."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import UUID4
from sqlalchemy import select

from app.services.create_idempotency import CREATE_RESPONSES, CreateKey, create_v2, read_v2_receipt
from app.dependencies import CurrentUser, Database, no_store
from app.models import Category
from app.routers.common import CONDITIONAL_WRITE_RESPONSES, PRIVATE_API_RESPONSES
from app.schemas.core_api import (
    CategoryOption, Confirmation, CoreAction, CoreReceipt, GoalCreate, GoalEdit, GoalResource,
    Life, MilestoneAction, MilestoneCreate, MilestoneEdit, MilestoneResource, PhaseCreate,
    PhaseEdit, PhaseResource, PlanCreate, PlanEdit, PlanResource,
)
from app.services import core_api as service
from app.db.transactions import begin_read_snapshot


router = APIRouter(prefix="/v2",dependencies=[Depends(no_store)],tags=["V2 planning"],
                   responses=PRIVATE_API_RESPONSES)
Limit = Annotated[int,Query(ge=1,le=100)]
_THRESHOLD_FIELDS = {"threshold_kind", "threshold_value", "threshold_unit", "threshold_sources",
                     "threshold_since", "include_history", "manual_done"}


def _create_payload(data, *, exclude_position: bool = False) -> dict:
    """Fingerprint payload; unset v18 threshold defaults stay out so legacy
    idempotency receipts keep matching after the schema extension."""
    exclude = _THRESHOLD_FIELDS - data.model_fields_set
    if exclude_position:
        exclude = exclude | {"position"}
    return data.model_dump(mode="json", exclude=exclude or None)
Offset = Annotated[int,Query(ge=0,le=1_000_000)]


@router.get("/create-operations/{key}", responses={404: {"description": "创建收据不存在"},
                                                 410: {"description": "创建收据已过期"}}, response_model=dict)
def create_receipt(key: UUID4, user: CurrentUser, db: Database) -> Response:
    return read_v2_receipt(db, user.id, str(key))


@router.get("/categories")
def categories(user: CurrentUser, db: Database) -> list[CategoryOption]:
    return [CategoryOption(id=row.id,name=row.name,system_key=row.system_key) for row in db.scalars(
        select(Category).where(Category.user_id==user.id,Category.deleted_at.is_(None),Category.archived_at.is_(None))
        .order_by(Category.name_key,Category.id))]


@router.get("/goals",response_model=list[GoalResource])
def goals(user: CurrentUser, db: Database, life: Life | None = None, confirmation: Confirmation | None = None,
          limit: Limit = 50, offset: Offset = 0) -> list[dict]:
    begin_read_snapshot(db)
    return service.list_resources(db,user.id,"goals",limit=limit,offset=offset,life=life,confirmation=confirmation)


@router.get("/plans",response_model=list[PlanResource])
def plans(user: CurrentUser, db: Database, life: Life | None = None, confirmation: Confirmation | None = None,
          limit: Limit = 50, offset: Offset = 0) -> list[dict]:
    begin_read_snapshot(db)
    return service.list_resources(db,user.id,"plans",limit=limit,offset=offset,life=life,confirmation=confirmation)


@router.get("/goals/{key}",response_model=GoalResource)
def goal(key: str, user: CurrentUser, db: Database) -> dict:
    begin_read_snapshot(db)
    return service.resource(db,service.active(db,user.id,"goals",key))


@router.get("/plans/{key}",response_model=PlanResource)
def plan(key: str, user: CurrentUser, db: Database) -> dict:
    begin_read_snapshot(db)
    return service.resource(db,service.active(db,user.id,"plans",key))


@router.post("/goals",status_code=201,response_model=GoalResource, responses=CREATE_RESPONSES)
def create_goal(data: GoalCreate,user: CurrentUser,db: Database, keys: CreateKey = None) -> dict:
    return create_v2(db, user.id, keys, "goals", data.model_dump(mode="json"),
                     lambda: service.build_create(db, user.id, "goals", data), GoalResource)


@router.post("/plans",status_code=201,response_model=PlanResource, responses=CREATE_RESPONSES)
def create_plan(data: PlanCreate,user: CurrentUser,db: Database, keys: CreateKey = None) -> dict:
    return create_v2(db, user.id, keys, "plans", data.model_dump(mode="json"),
                     lambda: service.build_create(db, user.id, "plans", data), PlanResource)


@router.patch("/goals/{key}",response_model=GoalResource,responses=CONDITIONAL_WRITE_RESPONSES)
def edit_goal(key: str,data: GoalEdit,user: CurrentUser,db: Database) -> dict:
    return service.edit(db,user.id,"goals",key,data)


@router.patch("/plans/{key}",response_model=PlanResource,responses=CONDITIONAL_WRITE_RESPONSES)
def edit_plan(key: str,data: PlanEdit,user: CurrentUser,db: Database) -> dict:
    return service.edit(db,user.id,"plans",key,data)


@router.get("/goals/{key}/milestones",response_model=list[MilestoneResource])
def milestones(key: str,user: CurrentUser,db: Database,limit: Limit = 50,offset: Offset = 0) -> list[dict]:
    begin_read_snapshot(db)
    return service.list_resources(db,user.id,"milestones",parent=key,limit=limit,offset=offset)


@router.post("/goals/{key}/milestones",response_model=MilestoneResource,status_code=201, responses=CREATE_RESPONSES)
def create_milestone(key: str,data: MilestoneCreate,user: CurrentUser,db: Database, keys: CreateKey = None) -> dict:
    return create_v2(db, user.id, keys, f"goals/{key}/milestones", _create_payload(data),
                     lambda: service.build_create(db, user.id, "milestones", data, parent=key), MilestoneResource)


@router.get("/plans/{key}/phases",response_model=list[PhaseResource])
def phases(key: str,user: CurrentUser,db: Database,life: Life | None = None,limit: Limit = 50,offset: Offset = 0) -> list[dict]:
    begin_read_snapshot(db)
    return service.list_resources(db,user.id,"phases",parent=key,limit=limit,offset=offset,life=life)


@router.post("/plans/{key}/phases",response_model=PhaseResource,status_code=201, responses=CREATE_RESPONSES)
def create_phase(key: str,data: PhaseCreate,user: CurrentUser,db: Database, keys: CreateKey = None) -> dict:
    legacy_payload = _create_payload(data)
    # The previous fingerprint treated omitted position and explicit zero alike.
    payload = _create_payload(data, exclude_position="position" not in data.model_fields_set)
    return create_v2(db, user.id, keys, f"plans/{key}/phases", payload,
                     lambda: service.build_create(db, user.id, "phases", data, parent=key), PhaseResource,
                     legacy_payload=legacy_payload)


@router.get("/milestones/{key}",response_model=MilestoneResource)
def milestone(key: str,user: CurrentUser,db: Database) -> dict:
    return service.resource(db,service.active(db,user.id,"milestones",key))


@router.get("/phases/{key}",response_model=PhaseResource)
def phase(key: str,user: CurrentUser,db: Database) -> dict:
    begin_read_snapshot(db)
    return service.resource(db,service.active(db,user.id,"phases",key))


@router.patch("/milestones/{key}",response_model=MilestoneResource,responses=CONDITIONAL_WRITE_RESPONSES)
def edit_milestone(key: str,data: MilestoneEdit,user: CurrentUser,db: Database) -> dict:
    return service.edit(db,user.id,"milestones",key,data)


@router.patch("/phases/{key}",response_model=PhaseResource,responses=CONDITIONAL_WRITE_RESPONSES)
def edit_phase(key: str,data: PhaseEdit,user: CurrentUser,db: Database) -> dict:
    return service.edit(db,user.id,"phases",key,data)


@router.post("/milestones/{key}/actions",response_model=CoreReceipt,responses=CONDITIONAL_WRITE_RESPONSES)
def milestone_action(key: str,data: MilestoneAction,user: CurrentUser,db: Database) -> dict:
    return service.command(db,user.id,"milestones",key,data)


@router.post("/{collection}/{key}/actions",response_model=CoreReceipt,responses=CONDITIONAL_WRITE_RESPONSES)
def core_action(collection: Literal["goals","plans","phases"],key: str,data: CoreAction,
                user: CurrentUser,db: Database) -> dict:
    return service.command(db,user.id,collection,key,data)
