"""DynamoDB persistence. Plans are keyed by user, so a query never reads another user's data."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from models import HistoryItem, PlanResult
from utils import get_env, get_env_int, log_event


class RepositoryError(RuntimeError):
    """A DynamoDB operation failed."""


class PlanRepository:
    def __init__(self, table_name: str | None = None, table: Any | None = None) -> None:
        self.table_name = table_name or get_env("TABLE_NAME")
        if table is None:
            import boto3

            table = boto3.resource("dynamodb").Table(self.table_name)
        self._table = table
        self.history_limit = get_env_int("HISTORY_LIMIT", 20)
        self.retention_days = get_env_int("RETENTION_DAYS", 90)

    def save_plan(self, user_id: str, tasks: str, plan: PlanResult) -> PlanResult:
        plan_id = str(uuid4())
        now = datetime.now(timezone.utc)
        created_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        item = {
            "userId": user_id,
            "sk": f"{created_at}#{plan_id}",
            "planId": plan_id,
            "tasks": tasks,
            "priority": plan.priority,
            "schedule": plan.schedule,
            "focusTip": plan.focus_tip,
            "motivation": plan.motivation,
            "createdAt": created_at,
            "expiresAt": int(time.time()) + self.retention_days * 86400,  # DynamoDB TTL attribute
        }
        try:
            self._table.put_item(Item=item)
        except Exception as exc:  # noqa: BLE001
            log_event(logging.ERROR, "dynamodb_put_failed", error=type(exc).__name__)
            raise RepositoryError("Failed to store the plan.") from exc
        plan.plan_id, plan.created_at = plan_id, created_at
        return plan

    def list_recent_plans(self, user_id: str) -> list[HistoryItem]:
        try:
            response = self._table.query(
                KeyConditionExpression="userId = :u",
                ExpressionAttributeValues={":u": user_id},
                ScanIndexForward=False,
                Limit=self.history_limit,
            )
        except Exception as exc:  # noqa: BLE001
            log_event(logging.ERROR, "dynamodb_query_failed", error=type(exc).__name__)
            raise RepositoryError("Failed to read plan history.") from exc
        return [HistoryItem.from_item(i) for i in response.get("Items", [])]

    def count_since(self, user_id: str, since_iso: str) -> int:
        """Plans the user created at or after `since_iso` (used for the daily limit)."""
        try:
            response = self._table.query(
                KeyConditionExpression="userId = :u AND sk >= :s",
                ExpressionAttributeValues={":u": user_id, ":s": since_iso},
                Select="COUNT",
            )
        except Exception as exc:  # noqa: BLE001
            log_event(logging.ERROR, "dynamodb_count_failed", error=type(exc).__name__)
            raise RepositoryError("Failed to check the daily limit.") from exc
        return int(response.get("Count", 0))
