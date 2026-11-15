from fastapi import APIRouter

from app.routers import auth, habits, history, plans, preferences, tasks

router = APIRouter(prefix="/api")
router.include_router(auth.router)
router.include_router(habits.router)
router.include_router(plans.router)
router.include_router(tasks.router)
router.include_router(history.router)
router.include_router(preferences.router)


@router.get("/health")
def health() -> dict[str, str]:
    """确认 API 服务能够响应请求。"""
    return {"status": "ok"}
