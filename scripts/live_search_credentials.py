"""Credential-reference and redaction contract for future providers."""

from __future__ import annotations

import json
from typing import Any, Mapping


REDACTED = "[REDACTED]"
SENSITIVE_KEY_PARTS = ("secret", "credential", "token", "password", "authorization")


def get_supported_credential_reference(provider_id: str) -> dict[str, Any]:
    """Return a reference description only; this module never loads a secret."""
    provider = str(provider_id).strip()
    return {
        "provider_id": provider or "disabled",
        "credential_required_in_baseline": False,
        "credential_reference_type": "external_runtime_reference",
        "credential_reference": f"runtime-secret:{provider}" if provider else "none",
        "credential_loaded": False,
    }


def validate_credential_configuration(configuration: Mapping[str, Any] | None) -> dict[str, Any]:
    """Reject inline secret material while allowing an external reference."""
    config = dict(configuration or {})
    violations: list[dict[str, str]] = []
    for key, value in config.items():
        lower = str(key).lower()
        if any(part in lower for part in SENSITIVE_KEY_PARTS) and key != "credential_reference":
            if value not in (None, "", REDACTED): violations.append({"field": str(key), "message": "inline credential material is forbidden"})
    reference = config.get("credential_reference")
    if reference is not None and (not isinstance(reference, str) or not reference.startswith("runtime-secret:")):
        violations.append({"field": "credential_reference", "message": "credential reference must use the external runtime-secret reference form"})
    return {"status": "passed" if not violations else "failed", "passed": not violations, "violations": violations, "credential_required": False}


def redact_secret(value: Any, secret: str | None = None) -> Any:
    """Recursively redact sensitive fields and any supplied secret value."""
    if isinstance(value, Mapping):
        result = {}
        for key, item in value.items():
            if any(part in str(key).lower() for part in SENSITIVE_KEY_PARTS): result[str(key)] = REDACTED
            else: result[str(key)] = redact_secret(item, secret)
        return result
    if isinstance(value, list): return [redact_secret(item, secret) for item in value]
    if isinstance(value, tuple): return [redact_secret(item, secret) for item in value]
    if isinstance(value, str) and secret: return value.replace(secret, REDACTED)
    return value


def detect_accidental_secret_logging(value: Any, secret: str) -> dict[str, Any]:
    serialized = json.dumps(value, sort_keys=True, default=str)
    exposed = bool(secret) and secret in serialized
    return {"passed": not exposed, "secret_exposed": exposed}


def describe_credential_status(provider_id: str, configuration: Mapping[str, Any] | None = None) -> dict[str, Any]:
    validation = validate_credential_configuration(configuration)
    return {**get_supported_credential_reference(provider_id), "configuration_valid": validation["passed"], "live_search_enabled": False, "credential_presence_enables_search": False}


def audit_safe_credential_metadata(provider_id: str, metadata: Mapping[str, Any], secret: str | None = None) -> dict[str, Any]:
    return {"provider_id": provider_id, "credential_status": "not_recorded", "metadata": redact_secret(metadata, secret)}
