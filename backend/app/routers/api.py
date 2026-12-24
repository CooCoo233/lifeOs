from fastapi import APIRouter

from app.routers import (
    auth, core_api, daily_brief, data_export, data_import, habit_linkage, habits, health, history, history_records, item_sync, plans, preferences, recommendations, recurrence,
    recycle_bin, tasks, task_v2, weather,
)

router = APIRouter(prefix="/api")
router.include_router(auth.router)
router.include_router(habits.router)
router.include_router(plans.router)
router.include_router(tasks.router)
router.include_router(history.router)
router.include_router(history.router_v2)
router.include_router(history.router_v3)
router.include_router(habit_linkage.router)
router.include_router(recurrence.router)
router.include_router(preferences.router)
router.include_router(weather.router)
router.include_router(health.router)
router.include_router(daily_brief.router)
router.include_router(data_export.router)
router.include_router(data_import.router)
router.include_router(recycle_bin.router)
# Before history_records: its generic /v2/{collection}/... PUT would shadow item settings.
router.include_router(item_sync.router)
router.include_router(recommendations.router)
router.include_router(history_records.router)
router.include_router(core_api.router)
router.include_router(task_v2.router)
router.include_router(history_records.edge_reader)


@router.get("/health")
def health() -> dict[str, str]:
    """确认 API 服务能够响应请求。"""
    return {"status": "ok"}
