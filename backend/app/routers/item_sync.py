"""V18 simulator sync endpoints under /api/v2 (registered via routers/api.py)."""

from fastapi import APIRouter, Depends

from app.dependencies import CurrentUser, Database, no_store
from app.routers.common import PRIVATE_API_RESPONSES
from app.schemas.item_sync import (
    ItemConvertRequest, ItemConvertResource, ItemKind, ItemSettingsResource, ItemSettingsUpdate,
    ThresholdProgressResource,
)
from app.services import item_sync as service

router = APIRouter(prefix="/v2", dependencies=[Depends(no_store)], tags=["V2 item sync"],
                   responses=PRIVATE_API_RESPONSES)


@router.get("/items/{kind}/{item_id}/settings", response_model=ItemSettingsResource)
def get_item_settings(kind: ItemKind, item_id: str, user: CurrentUser, db: Database) -> dict:
    """Return stored settings, or manual defaults with persisted=false."""
    return service.get_settings(db, user.id, kind, item_id)


@router.put("/items/{kind}/{item_id}/settings", response_model=ItemSettingsResource)
def put_item_settings(kind: ItemKind, item_id: str, data: ItemSettingsUpdate,
                      user: CurrentUser, db: Database) -> dict:
    """Full-replace upsert; goal_id/longterm_id are validated logical FKs."""
    return service.put_settings(db, user.id, kind, item_id, data)


@router.post("/items/{kind}/{item_id}/convert", response_model=ItemConvertResource)
def convert_item(kind: ItemKind, item_id: str, data: ItemConvertRequest,
                 user: CurrentUser, db: Database) -> dict:
    """Settings-level kind conversion only; entity_migrated is always false."""
    return service.convert_item(db, user.id, kind, item_id, data.target_kind)


@router.get("/milestones/{key}/threshold-progress", response_model=ThresholdProgressResource)
def milestone_threshold_progress(key: str, user: CurrentUser, db: Database) -> dict:
    return service.threshold_progress(db, user.id, "milestones", key)


@router.get("/phases/{key}/threshold-progress", response_model=ThresholdProgressResource)
def phase_threshold_progress(key: str, user: CurrentUser, db: Database) -> dict:
    return service.threshold_progress(db, user.id, "phases", key)
