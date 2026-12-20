"""Static recommendation templates (2026-12-20 simulator design).

Templates are read-only suggestions. Adding one goes through the existing
create endpoints (habits / tasks / v2 goals / v2 plans) plus the item
settings PUT for frequency/type/target; there is no template write API.
``icon`` values are the mobile 16-icon ids (star is the default icon).
"""

from typing import Literal

from pydantic import BaseModel

from app.schemas.item_sync import FrequencySetting, HabitType

RecommendationScope = Literal["habit", "plan", "task", "goal", "longterm"]
IconId = Literal[
    "star", "sport", "run", "read", "study", "rise", "water", "sleep",
    "meal", "work", "write", "meditate", "music", "money", "health", "home",
]


class TemplateHabit(BaseModel):
    """A habit a template derives/associates (created via POST /api/habits)."""

    title: str
    icon: IconId
    frequency: FrequencySetting
    habit_type: HabitType
    daily_target: float | None = None
    unit: str | None = None


class TemplateThreshold(BaseModel):
    """Cumulative stage/milestone threshold; counts actual check-ins only."""

    name: str
    threshold_kind: Literal["count", "sum"]
    threshold_value: float
    threshold_unit: str | None = None
    cumulative: bool = True


class RecommendationTemplate(BaseModel):
    id: str
    scope: RecommendationScope
    category: str
    category_label: str
    title: str
    description: str
    icon: IconId
    # Existing endpoint the client creates through; settings follow via
    # PUT /api/v2/items/{kind}/{id}/settings where applicable.
    create_via: str
    frequency: FrequencySetting | None = None
    habit_type: HabitType | None = None
    daily_target: float | None = None
    unit: str | None = None
    derived_habits: list[TemplateHabit] = []
    associated_habits: list[TemplateHabit] = []
    stage_thresholds: list[TemplateThreshold] = []
    milestones: list[TemplateThreshold] = []
    plan_time: str | None = None  # plan scope: suggested time of day HH:MM


class RecommendationList(BaseModel):
    scope: RecommendationScope
    items: list[RecommendationTemplate]
