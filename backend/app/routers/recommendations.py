"""Static recommendation templates under /api/v2 (read-only)."""

from fastapi import APIRouter, Depends

from app.dependencies import CurrentUser, no_store
from app.routers.common import PRIVATE_API_RESPONSES
from app.schemas.recommendations import RecommendationList, RecommendationScope
from app.services import recommendations as service

router = APIRouter(prefix="/v2", dependencies=[Depends(no_store)], tags=["V2 recommendations"],
                   responses=PRIVATE_API_RESPONSES)


@router.get("/recommendations", response_model=RecommendationList)
def list_recommendations(scope: RecommendationScope, user: CurrentUser) -> dict:
    """Templates for one page scope; adding uses existing create endpoints."""
    return service.list_templates(scope)
