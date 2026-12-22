"""Private recycle bin and deletion impact endpoints."""

from fastapi import APIRouter, Depends, Response

from app.dependencies import CurrentUser, Database, no_store
from app.schemas.history_v14 import EntityKind, PurgeRequest, RestoreRequest
from app.services import recycle_bin as recycle


router = APIRouter(prefix="/v2",dependencies=[Depends(no_store)])


@router.get("/recycle-bin")
def list_recycled(user: CurrentUser, db: Database) -> list[dict]:
    return recycle.recycle_list(db,user.id)


@router.get("/{kind}/{key}/delete-impact")
def deletion_impact(kind: EntityKind, key: str, user: CurrentUser, db: Database) -> dict:
    return recycle.impact(db,user.id,kind,key)


@router.delete("/{kind}/{key}",status_code=204)
def delete_entity(kind: EntityKind, key: str, user: CurrentUser, db: Database) -> Response:
    recycle.soft_delete(db,user.id,kind,key)
    return Response(status_code=204)


@router.post("/recycle-bin/{kind}/{key}/restore",status_code=204,
             responses={404: {"description": "资源不存在"}, 409: {"description": "删除版本、操作身份或引用冲突"}})
def restore_entity(kind: EntityKind, key: str, data: RestoreRequest, user: CurrentUser, db: Database) -> Response:
    recycle.restore(db,user.id,kind,key,str(data.operation_id),data.expected_revision,data.new_name)
    return Response(status_code=204)


@router.post("/recycle-bin/{kind}/{key}/purge")
def purge_entity(kind: EntityKind, key: str, data: PurgeRequest, user: CurrentUser, db: Database) -> dict:
    return recycle.purge(db,user.id,kind,key,str(data.operation_id),data.expected_revision)
