"""Amazon Bedrock Guardrails through ApplyGuardrail.

The Landing Zone owns the guardrail and it lives in the primary Region (af-south-1). Guardrails are
Regional, so they cannot be attached to the Ireland model call; ApplyGuardrail is called in the
guardrail's own Region instead, on the input before the model and on the plan after it. Any failure
blocks the request (fail closed).
"""

from __future__ import annotations

import logging
from typing import Any

from utils import log_event


class GuardrailError(RuntimeError):
    """The safety check could not run."""


class GuardrailBlocked(Exception):
    """The guardrail intervened on the content."""


class Guardrail:
    def __init__(self, guardrail_id: str, version: str, region: str, client: Any | None = None) -> None:
        self.enabled = bool(guardrail_id)
        self.guardrail_id = guardrail_id
        self.version = version or "DRAFT"
        if self.enabled:
            if client is None:
                import boto3

                client = boto3.client("bedrock-runtime", region_name=region)
            self._client = client

    def check(self, source: str, text: str) -> None:
        """Raise GuardrailBlocked when the guardrail intervenes; do nothing when it is off."""
        if not self.enabled:
            return
        try:
            response = self._client.apply_guardrail(
                guardrailIdentifier=self.guardrail_id,
                guardrailVersion=self.version,
                source=source,
                content=[{"text": {"text": text}}],
            )
        except Exception as exc:  # noqa: BLE001 - fail closed on any error
            log_event(logging.ERROR, "guardrail_failed", source=source, error=type(exc).__name__)
            raise GuardrailError("The safety check is unavailable.") from exc
        if response.get("action") == "GUARDRAIL_INTERVENED":
            log_event(logging.WARNING, "guardrail_intervened", source=source)
            raise GuardrailBlocked(source)
