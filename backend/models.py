"""Domain models and validation for the planner."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class ValidationError(ValueError):
    """Raised when a model response or request fails validation."""


@dataclass(slots=True)
class PlanResult:
    priority: list[str]
    schedule: list[str]
    focus_tip: str
    motivation: str
    plan_id: str | None = None
    created_at: str | None = None

    def to_api_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "priority": self.priority,
            "schedule": self.schedule,
            "focus_tip": self.focus_tip,
            "motivation": self.motivation,
        }
        if self.plan_id is not None:
            payload["planId"] = self.plan_id
        if self.created_at is not None:
            payload["createdAt"] = self.created_at
        return payload

    def as_text(self) -> str:
        """Flat text of the plan, used for the output guardrail check."""
        return "\n".join([*self.priority, *self.schedule, self.focus_tip, self.motivation])


@dataclass(slots=True)
class HistoryItem:
    plan_id: str
    tasks: str
    priority: list[str]
    schedule: list[str]
    focus_tip: str
    motivation: str
    created_at: str

    def to_api_dict(self) -> dict[str, Any]:
        return {
            "planId": self.plan_id,
            "tasks": self.tasks,
            "priority": self.priority,
            "schedule": self.schedule,
            "focus_tip": self.focus_tip,
            "motivation": self.motivation,
            "createdAt": self.created_at,
        }

    @classmethod
    def from_item(cls, item: dict[str, Any]) -> "HistoryItem":
        return cls(
            plan_id=str(item.get("planId", "")),
            tasks=str(item.get("tasks", "")),
            priority=_str_list(item.get("priority")),
            schedule=_str_list(item.get("schedule")),
            focus_tip=str(item.get("focusTip", "")),
            motivation=str(item.get("motivation", "")),
            created_at=str(item.get("createdAt", "")),
        )


def _str_list(value: Any) -> list[str]:
    return [str(v) for v in value] if isinstance(value, list) else []


def parse_plan_payload(data: dict[str, Any]) -> PlanResult:
    """Validate a model JSON object and normalise it into a PlanResult."""
    if not isinstance(data, dict):
        raise ValidationError("Plan payload must be a JSON object.")
    priority = data.get("priority")
    schedule = data.get("schedule")
    focus_tip = data.get("focus_tip", data.get("focusTip", ""))
    motivation = data.get("motivation", "")

    if not isinstance(priority, list) or not priority:
        raise ValidationError("Plan must include a non-empty 'priority' array.")
    if not isinstance(schedule, list) or not schedule:
        raise ValidationError("Plan must include a non-empty 'schedule' array.")
    if not isinstance(focus_tip, str) or not focus_tip.strip():
        raise ValidationError("Plan must include a non-empty 'focus_tip' string.")
    if not isinstance(motivation, str) or not motivation.strip():
        raise ValidationError("Plan must include a non-empty 'motivation' string.")

    return PlanResult(
        priority=[str(i).strip() for i in priority if str(i).strip()],
        schedule=[str(i).strip() for i in schedule if str(i).strip()],
        focus_tip=focus_tip.strip(),
        motivation=motivation.strip(),
    )
