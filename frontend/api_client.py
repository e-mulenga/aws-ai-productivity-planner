"""Client for the planner function.

The web service runs in private subnets without NAT, so it reaches the function through the Lambda
interface endpoint with a signed Invoke call (task role, lambda:InvokeFunction on one function). It
forwards the Application Load Balancer's signed `x-amzn-oidc-data` token; the function verifies it.
"""

from __future__ import annotations

import json
import os
from typing import Any

DEFAULT_TIMEOUT_SECONDS = 60


class ApiError(Exception):
    """The planner returned an error or could not be reached."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def function_name() -> str:
    return os.environ.get("PLANNER_FUNCTION_NAME", "").strip()


def _lambda_client() -> Any:
    import boto3
    from botocore.config import Config

    return boto3.client(
        "lambda",
        region_name=os.environ.get("AWS_REGION", "af-south-1"),
        config=Config(read_timeout=DEFAULT_TIMEOUT_SECONDS, connect_timeout=5, retries={"max_attempts": 2}),
    )


def _invoke(payload: dict[str, Any], client: Any | None = None) -> dict[str, Any]:
    name = function_name()
    if not name:
        raise ApiError("PLANNER_FUNCTION_NAME is not configured.")
    try:
        response = (client or _lambda_client()).invoke(
            FunctionName=name, InvocationType="RequestResponse", Payload=json.dumps(payload).encode("utf-8")
        )
    except Exception as exc:  # noqa: BLE001
        raise ApiError("Could not reach the planner service. Please try again.") from exc

    if response.get("FunctionError"):
        raise ApiError("The planner service failed. Please try again.")
    try:
        result = json.loads(response["Payload"].read())
        body = json.loads(result.get("body") or "{}")
        status = int(result.get("statusCode", 500))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ApiError("The planner returned an unexpected response.") from exc

    if status >= 400:
        message = str(body.get("error") or "Request failed.") if isinstance(body, dict) else "Request failed."
        raise ApiError(message, status_code=status)
    if not isinstance(body, dict):
        raise ApiError("Unexpected response shape.")
    return body


def generate_plan(tasks: str, oidc_data: str, client: Any | None = None) -> dict[str, Any]:
    return _invoke({"action": "generate_plan", "oidcData": oidc_data, "tasks": tasks}, client)


def fetch_history(oidc_data: str, client: Any | None = None) -> list[dict[str, Any]]:
    plans = _invoke({"action": "history", "oidcData": oidc_data}, client).get("plans", [])
    if not isinstance(plans, list):
        raise ApiError("History response was malformed.")
    return plans
