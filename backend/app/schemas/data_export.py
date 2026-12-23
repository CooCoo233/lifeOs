"""Field allowlists and relation keys of the portable V1 data package."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, JsonValue
from sqlalchemy import Table

from app import models


class ExportManifest(BaseModel):
    collections: dict[str, int]
    excluded: list[str]
    sensitive: list[str]
    data_sha256: str


class ExportData(BaseModel):
    collections: dict[str, list[dict[str, JsonValue]]]
    history_coverage: dict[Literal["started_at"], str]
    provenance: dict[str, JsonValue] | None = None


class ExportPackage(BaseModel):
    format: Literal["lifeos.user-data"]
    format_version: Literal[2, 3]
    export_id: UUID
    exported_at: datetime
    business_timezone: Literal["Asia/Shanghai"]
    source_schema_version: int
    manifest: ExportManifest
    data: ExportData


class ExportError(BaseModel):
    code: str
    message: str


class ExportErrorResponse(BaseModel):
    detail: ExportError


@dataclass(frozen=True)
class Collection:
    table: Table
    fields: tuple[str, ...]
    refs: tuple[tuple[str, str], ...]
    frozen: bool = False


def collection(model, fields: str, *, refs: str = "", frozen: bool = False) -> Collection:
    return Collection(model.__table__, tuple(fields.split()), tuple(
        (field, target) for field, _, target in (item.partition(":") for item in refs.split())
    ), frozen)


RECOVERY = "id revision deleted_at"
LIFECYCLE = "life confirmation completed_at remind_on"
COLLECTIONS = {
    "arrangements": collection(models.DailyPlanArrangement, f"{RECOVERY} task_id arrangement_date time",
                               refs="task_id:tasks"),
    "audit_events": collection(models.AuditEvent, "id subject_kind subject_key event_type business_date "
                               "recorded_at actor_kind related_event_id before_json after_json result_json"),
    "categories": collection(models.Category, f"{RECOVERY} name name_key system_key archived_at"),
    "daily_plans": collection(models.Plan, f"{RECOVERY} plan_date title time done"),
    "goal_habits": collection(models.GoalHabit, "goal_id habit_id", refs="goal_id:goals habit_id:habits"),
    "goal_plans": collection(models.GoalPlan, "goal_id plan_id", refs="goal_id:goals plan_id:project_plans"),
    "goal_progress_snapshots": collection(models.GoalProgressSnapshot, "id goal_key as_of_date captured_at "
                                          "schema_version formula_version payload", frozen=True),
    "goal_tasks": collection(models.GoalTask, "goal_id task_id", refs="goal_id:goals task_id:tasks"),
    "goals": collection(models.Goal, f"{RECOVERY} {LIFECYCLE} name description time_type start_date "
                        "target_date category_id completed_on", refs="category_id:categories"),
    "habit_checkin_sources": collection(models.HabitCheckinSource, "habit_id checkin_date source_event_id "
                                       "kind effect released_by",
                                       refs="source_event_id:audit_events released_by:audit_events"),
    "habit_checkins": collection(models.HabitCheckin, "habit_id checkin_date completed state value revision "
                                 "created_at updated_at", refs="habit_id:habits"),
    "habit_plan_links": collection(models.HabitPlanLink, "habit_id plan_id", refs="habit_id:habits plan_id:daily_plans"),
    "habit_rule_versions": collection(models.HabitRuleVersion, "habit_id effective_from status name note "
                                      "frequency_kind weekly_target created_at"),
    "habits": collection(models.Habit, f"{RECOVERY} name note created_on"),
    "history_snapshots": collection(models.HistorySnapshot, "id record_date schema_version created_at payload",
                                    frozen=True),
    "milestone_plans": collection(models.MilestonePlan, "milestone_id plan_id",
                                  refs="milestone_id:milestones plan_id:project_plans"),
    "milestones": collection(models.Milestone, f"{RECOVERY} goal_id name description expected_on completed_at "
                             "threshold_kind threshold_value threshold_unit threshold_sources "
                             "threshold_since include_history manual_done", refs="goal_id:goals"),
    "plan_habits": collection(models.PlanHabit, "plan_id habit_id phase_id", refs="habit_id:habits"),
    "plan_phases": collection(models.PlanPhase, f"{RECOVERY} {LIFECYCLE} plan_id name start_date end_date position "
                              "threshold_kind threshold_value threshold_unit threshold_sources "
                              "threshold_since include_history manual_done",
                              refs="plan_id:project_plans"),
    "plan_progress_snapshots": collection(models.PlanProgressSnapshot, "id plan_key as_of_date captured_at "
                                          "schema_version formula_version payload", frozen=True),
    "plan_tasks": collection(models.PlanTask, "plan_id task_id phase_id", refs="task_id:tasks"),
    "preferences": collection(models.UserPreference, "week_start updated_at"),
    "item_settings": collection(models.ItemSettings, "item_id item_kind expectation_kind expectation_from "
                               "expectation_until daily_target unit multi goal_id longterm_id "
                               "frequency_type frequency_value habit_type updated_at"),
    "health_daily": collection(models.HealthDaily, "date steps sleep_secs sleep_score resting_hr "
                               "avg_sleeping_hr source synced_at"),
    "health_sync_state": collection(models.HealthSyncState, "last_attempt_at last_success_at last_error "
                                    "data_through_date backfill_completed_at"),
    "project_plans": collection(models.ProjectPlan, f"{RECOVERY} {LIFECYCLE} name description start_date end_date "
                                "kind category_id", refs="category_id:categories"),
    "task_habits": collection(models.TaskHabit, "task_id habit_id", refs="task_id:tasks habit_id:habits"),
    "task_occurrences": collection(models.TaskOccurrence, "task_id template_id slot_key template_revision "
                                   "rule_snapshot instance_overridden", refs="task_id:tasks template_id:task_templates"),
    "task_template_revisions": collection(models.TaskTemplateRevision, "template_id revision effective_on "
                                          "event recorded_at snapshot"),
    "task_templates": collection(models.TaskTemplate, f"{RECOVERY} title description note priority frequency "
                                 "anchor_date end_date state"),
    "tasks": collection(models.Task, f"{RECOVERY} title priority due note created_at updated_at description "
                        "scheduled_date category_id life outcome completed_at remind_on completion_time_known "
                        "current_completion_id", refs="category_id:categories current_completion_id:audit_events"),
}

EXCLUDED = (
    "account_credentials", "daily_brief", "database_metadata", "operation_receipts", "tags", "task_steps",
)

# Account-owned health rows travel with a full backup but are marked sensitive.
SENSITIVE = (
    "health_daily", "health_sync_state",
)
