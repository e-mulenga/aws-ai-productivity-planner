"""Amazon Bedrock Converse client for plan generation.

Amazon Nova 2 Lite is not offered in af-south-1, so the client targets Ireland (eu-west-1) through the
EU cross-Region inference profile. Requests stay inside EU Regions (docs/regional-availability.md).
"""

from __future__ import annotations

import logging
from typing import Any

from models import PlanResult, ValidationError, parse_plan_payload
from prompt import SYSTEM_PROMPT, build_user_prompt
from utils import extract_json_object, get_env, log_event


class BedrockError(RuntimeError):
    """Model invocation or response parsing failed."""


class BedrockClient:
    def __init__(self, model_id: str | None = None, region: str | None = None, client: Any | None = None) -> None:
        self.model_id = model_id or get_env("BEDROCK_MODEL_ID")
        self.region = region or get_env("BEDROCK_REGION")
        if client is None:
            import boto3

            client = boto3.client("bedrock-runtime", region_name=self.region)
        self._client = client

    def generate_plan(self, tasks: str) -> PlanResult:
        log_event(logging.INFO, "bedrock_invoke_start", model_id=self.model_id, tasks_chars=len(tasks))
        try:
            response = self._client.converse(
                modelId=self.model_id,
                system=[{"text": SYSTEM_PROMPT}],
                messages=[{"role": "user", "content": [{"text": build_user_prompt(tasks)}]}],
                inferenceConfig={"maxTokens": 1500, "temperature": 0.55, "topP": 0.9},
            )
        except Exception as exc:  # noqa: BLE001 - botocore errors and anything unexpected
            log_event(logging.ERROR, "bedrock_invoke_failed", model_id=self.model_id, error=type(exc).__name__)
            raise BedrockError("Failed to invoke Amazon Bedrock.") from exc

        text = self._extract_text(response)
        log_event(logging.INFO, "bedrock_invoke_success", model_id=self.model_id, response_chars=len(text))
        try:
            return parse_plan_payload(extract_json_object(text))
        except (ValueError, ValidationError) as exc:
            # The response is user-derived content, so only its size is logged.
            log_event(logging.ERROR, "bedrock_parse_failed", response_chars=len(text))
            raise BedrockError("Bedrock returned an invalid plan payload.") from exc

    @staticmethod
    def _extract_text(response: dict[str, Any]) -> str:
        try:
            content = response["output"]["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise BedrockError("Unexpected Bedrock response shape.") from exc
        # Reasoning blocks (Nova 2) carry no "text" key at the top level, so only text blocks are kept.
        text = "\n".join(str(b["text"]) for b in content if isinstance(b, dict) and "text" in b).strip()
        if not text:
            raise BedrockError("Bedrock returned an empty response.")
        return text
