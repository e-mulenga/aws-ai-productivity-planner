"""Shared helpers: structured logging, environment access, HTTP-style responses, JSON extraction."""

from __future__ import annotations

import base64
import json
import logging
import os
import re
from typing import Any


def configure_logging() -> logging.Logger:
    log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
    log = logging.getLogger("planner")
    if not log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        log.addHandler(handler)
    log.setLevel(log_level)
    log.propagate = False
    return log


logger = configure_logging()


def log_event(level: int, message: str, **fields: Any) -> None:
    """Emit one structured JSON log line. Never pass user content (tasks, plans) as a field."""
    logger.log(level, json.dumps({"message": message, **fields}, default=str))


def get_env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None or value == "":
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def get_env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return int(raw)


def api_response(status_code: int, body: dict[str, Any] | list[Any]) -> dict[str, Any]:
    """Response shape shared by the HTTP API (payload 2.0) and the direct invocation path."""
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
        "body": json.dumps(body),
    }


def error_response(status_code: int, message: str, **extra: Any) -> dict[str, Any]:
    return api_response(status_code, {"error": message, **extra})


def parse_json_body(event: dict[str, Any]) -> dict[str, Any]:
    body = event.get("body")
    if body is None or body == "":
        return {}
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8")
    if isinstance(body, dict):
        return body
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError as exc:
        raise ValueError("Request body must be valid JSON.") from exc
    if not isinstance(parsed, dict):
        raise ValueError("Request body must be a JSON object.")
    return parsed


def extract_json_object(text: str) -> dict[str, Any]:
    """Extract the first JSON object from model output (tolerates markdown fences)."""
    cleaned = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fenced:
        cleaned = fenced.group(1).strip()
    else:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("No JSON object found in model response.")
        cleaned = cleaned[start : end + 1]
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError("Model response was not valid JSON.") from exc
    if not isinstance(data, dict):
        raise ValueError("Model JSON must be an object.")
    return data
