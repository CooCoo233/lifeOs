"""Recorded confirmation inputs and their identity-preserving translation."""

from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict, TypeAdapter

from app.services.audit import fingerprint

Life = Literal["not_started", "in_progress", "on_hold", "archived"]
Confirmation = Literal["active", "pending", "completed"]
CORE_SUBJECTS = frozenset(("goal", "project_plan", "phase"))


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TaskInput(_Record):
    task_id: str
    life: Life
    outcome: Literal["open", "pending", "completed", "skipped"]
    event_ref: str | None


class TaskBasis(_Record):
    kind: Literal["tasks"] = "tasks"
    end_date: str | None
    reached: bool
    tasks: list[TaskInput]


class PhaseInput(_Record):
    subject_key: str
    life: Life
    confirmation: Confirmation
    completed_at: str | None
    eligible: bool
    basis: TaskBasis


class PhaseBasis(_Record):
    kind: Literal["phases"] = "phases"
    phases: list[PhaseInput]


class PlanInput(_Record):
    subject_key: str
    life: Life
    confirmation: Confirmation
    completed_at: str | None
    eligible: bool
    basis: TaskBasis | PhaseBasis


class MilestoneInput(_Record):
    milestone_id: str
    completed_at: str | None


class GoalBasis(_Record):
    kind: Literal["goal"] = "goal"
    milestones: list[MilestoneInput]
    plans: list[PlanInput]


Basis = TaskBasis | PhaseBasis | GoalBasis
BASIS = TypeAdapter(Basis)


def evidence_digest(basis: Basis) -> str:
    """Digest stored on audit rows. Keep this projection stable so existing rows still match."""
    def child(item: PhaseInput | PlanInput) -> tuple:
        return (item.subject_key, item.life, item.confirmation,
                int(item.completed_at) if item.completed_at is not None else None,
                item.eligible, evidence_digest(item.basis))

    if isinstance(basis, TaskBasis):
        tasks = sorted(basis.tasks, key=lambda item: item.task_id)
        return fingerprint(basis.end_date, basis.reached, [
            (item.task_id, item.life, item.outcome, item.event_ref) for item in tasks
        ])
    if isinstance(basis, PhaseBasis):
        return fingerprint([child(phase) for phase in sorted(basis.phases, key=lambda item: item.subject_key)])
    return fingerprint([
        (item.milestone_id, int(item.completed_at) if item.completed_at is not None else None)
        for item in sorted(basis.milestones, key=lambda item: item.milestone_id)
    ], [child(plan) for plan in sorted(basis.plans, key=lambda item: item.subject_key)])


def translate_basis(basis: Basis, entity: Callable[[str, str], str],
                    event: Callable[[str, str], str]) -> Basis:
    """Translate recorded IDs only. No live state participates in this operation."""
    if isinstance(basis, TaskBasis):
        return basis.model_copy(update={"tasks": [
            item.model_copy(update={
                "task_id": entity("tasks", item.task_id),
                "event_ref": event(item.task_id, item.event_ref) if item.event_ref is not None else None,
            }) for item in basis.tasks
        ]})
    if isinstance(basis, PhaseBasis):
        return basis.model_copy(update={"phases": [
            phase.model_copy(update={"subject_key": entity("plan_phases", phase.subject_key),
                                     "basis": translate_basis(phase.basis, entity, event)})
            for phase in basis.phases
        ]})
    return basis.model_copy(update={
        "milestones": [item.model_copy(update={"milestone_id": entity("milestones", item.milestone_id)})
                       for item in basis.milestones],
        "plans": [plan.model_copy(update={"subject_key": entity("project_plans", plan.subject_key),
                                         "basis": translate_basis(plan.basis, entity, event)})
                  for plan in basis.plans],
    })


def decision_role(subject: str, before: dict | None, after: dict) -> str | None:
    """Classify explicit confirmation transitions using the event's own states."""
    if subject not in CORE_SUBJECTS:
        return None
    action = after.get("action")
    previous = (before or {}).get("confirmation")
    if action == "evaluate" or (action == "resume" and previous == "active" and
                                after.get("confirmation") == "pending"):
        return "proposal"
    if action == "decline" or (action == "confirm" and previous == "pending"):
        return "decision"
    if action == "confirm":
        return "manual" if previous == "active" else "unresolved"
    return None
