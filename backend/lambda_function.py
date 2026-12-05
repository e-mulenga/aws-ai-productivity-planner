"""Lambda entrypoint.

Routes (HTTP API, Cognito JWT authorizer):  POST /generate-plan, GET /history
Direct invocation (web service, IAM):        {"action": "generate_plan" | "history", "oidcData": "<ALB token>", "tasks": "..."}
Both return {"statusCode", "headers", "body"}.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any

from bedrock import BedrockClient, BedrockError
from guardrail import Guardrail, GuardrailBlocked, GuardrailError
from identity import IdentityError, user_from_http_event, verify_alb_identity
from repository import PlanRepository, RepositoryError
from utils import api_response, error_response, get_env_int, log_event, parse_json_body

_bedrock: BedrockClient | None = None
_repo: PlanRepository | None = None
_guardrail: Guardrail | None = None


def _get_bedrock() -> BedrockClient:
    global _bedrock
    if _bedrock is None:
        _bedrock = BedrockClient()
    return _bedrock


def _get_repo() -> PlanRepository:
    global _repo
    if _repo is None:
        _repo = PlanRepository()
    return _repo


def _get_guardrail() -> Guardrail:
    global _guardrail
    if _guardrail is None:
        _guardrail = Guardrail(
            os.environ.get("GUARDRAIL_ID", ""),
            os.environ.get("GUARDRAIL_VERSION", ""),
            os.environ.get("GUARDRAIL_REGION", ""),
        )
    return _guardrail


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    request_id = getattr(context, "aws_request_id", "local")
    # AUTH_MODE decides which entry path this deployed function accepts, so neither path can be used to forge
    # the other: "alb" = direct invoke from the web task (signed token verified here), "jwt" = API Gateway
    # (authorizer claims). Unset refuses everything.
    mode = os.environ.get("AUTH_MODE", "")
    try:
        if mode == "jwt" and "routeKey" in event:
            route = event["routeKey"]
            user_id = user_from_http_event(event)
            body_source = event
        elif mode == "alb" and event.get("action") in {"generate_plan", "history"}:
            route = "POST /generate-plan" if event["action"] == "generate_plan" else "GET /history"
            user_id = verify_alb_identity(
                str(event.get("oidcData", "")),
                expected_signer=os.environ.get("ALB_ARN", ""),
                region=os.environ.get("ALB_REGION", ""),
                key_url_template=os.environ.get(
                    "ALB_KEY_URL_TEMPLATE", "https://public-keys.auth.elb.{region}.amazonaws.com/{kid}"
                ),
            )
            body_source = {"body": {"tasks": event.get("tasks", "")}}
        else:
            return error_response(400, "Unsupported request.")
    except IdentityError:
        log_event(logging.WARNING, "identity_rejected", request_id=request_id)
        return error_response(401, "Unauthorized.")

    log_event(logging.INFO, "request_received", route=route, request_id=request_id)
    try:
        if route == "POST /generate-plan":
            return handle_generate_plan(user_id, body_source)
        if route == "GET /history":
            return handle_history(user_id)
        return error_response(404, "Route not found.")
    except Exception as exc:  # noqa: BLE001 - last-resort guard; the message never leaks details
        log_event(logging.ERROR, "unhandled_error", error=type(exc).__name__, request_id=request_id)
        return error_response(500, "Internal server error.")


def handle_generate_plan(user_id: str, event: dict[str, Any]) -> dict[str, Any]:
    try:
        body = parse_json_body(event)
    except ValueError as exc:
        return error_response(400, str(exc))

    tasks = body.get("tasks", "")
    if not isinstance(tasks, str) or not tasks.strip():
        return error_response(400, "'tasks' must be a non-empty string.")
    tasks = tasks.strip()
    max_chars = get_env_int("MAX_TASKS_CHARS", 4000)
    if len(tasks) > max_chars:
        return error_response(400, f"'tasks' exceeds maximum length of {max_chars} characters.", max_tasks_chars=max_chars)

    repo = _get_repo()
    limit = get_env_int("DAILY_PLAN_LIMIT", 25)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00Z")
    try:
        if repo.count_since(user_id, today) >= limit:
            return error_response(429, f"Daily limit of {limit} plans reached. Try again tomorrow.")
    except RepositoryError as exc:
        return error_response(500, str(exc))

    guardrail = _get_guardrail()
    try:
        guardrail.check("INPUT", tasks)
        plan = _get_bedrock().generate_plan(tasks)
        guardrail.check("OUTPUT", plan.as_text())
    except GuardrailBlocked:
        return error_response(422, "This request was blocked by the content policy.")
    except GuardrailError as exc:
        return error_response(503, str(exc))
    except BedrockError as exc:
        return error_response(502, str(exc))

    try:
        plan = repo.save_plan(user_id, tasks, plan)
    except RepositoryError as exc:
        log_event(logging.ERROR, "persist_degraded", error=str(exc))
        payload = plan.to_api_dict()
        payload["warning"] = "Plan generated but not saved to history."
        return api_response(200, payload)

    log_event(logging.INFO, "generate_plan_success", plan_id=plan.plan_id, priority_count=len(plan.priority))
    return api_response(200, plan.to_api_dict())


def handle_history(user_id: str) -> dict[str, Any]:
    try:
        plans = _get_repo().list_recent_plans(user_id)
    except RepositoryError as exc:
        return error_response(500, str(exc))
    return api_response(200, {"plans": [p.to_api_dict() for p in plans]})
