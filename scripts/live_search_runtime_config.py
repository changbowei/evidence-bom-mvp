"""Disabled runtime configuration contract for a future search provider."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping


CONFIG_PATH = "config/live_search_runtime_config.json"
DEFAULT_CONFIG = {
    "live_search_enabled": False,
    "network_access_allowed": False,
    "provider_clients_enabled": False,
    "provider_id": "disabled",
    "maximum_results": 10,
    "timeout_seconds": 10,
    "requests_per_minute": 10,
    "domain_allowlist": [],
    "domain_denylist": [],
    "audit_queries": True,
    "redact_credentials_in_logs": True,
    "candidate_only_output_required": True,
}


class LiveSearchRuntimeConfigError(ValueError):
    """Raised when runtime configuration violates the disabled contract."""


def get_live_search_runtime_config(root: Path | str) -> dict[str, Any]:
    """Load explicit JSON configuration, defaulting to fully disabled."""
    path = Path(root) / CONFIG_PATH
    if not path.is_file():
        return dict(DEFAULT_CONFIG)
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise LiveSearchRuntimeConfigError("runtime configuration is invalid JSON") from error
    if not isinstance(loaded, Mapping):
        raise LiveSearchRuntimeConfigError("runtime configuration must be an object")
    unknown = sorted(set(loaded) - set(DEFAULT_CONFIG))
    if unknown:
        raise LiveSearchRuntimeConfigError(f"unsupported runtime configuration field: {unknown[0]}")
    config = dict(DEFAULT_CONFIG); config.update(loaded)
    validation = validate_live_search_runtime_config(config)
    if not validation["passed"]:
        raise LiveSearchRuntimeConfigError(validation["violations"][0]["message"])
    return config


def validate_live_search_runtime_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """Validate safe types and the Step 58B+59 disabled baseline."""
    violations: list[dict[str, str]] = []
    if not isinstance(config, Mapping):
        return _result([_violation("config", "runtime configuration must be an object")])
    for field in ("live_search_enabled", "network_access_allowed", "provider_clients_enabled"):
        if config.get(field) is not False:
            violations.append(_violation(field, f"{field} must remain false in the repository baseline"))
    if config.get("candidate_only_output_required") is not True:
        violations.append(_violation("candidate_only_output_required", "candidate-only output must remain required"))
    for field, minimum, maximum in (("maximum_results", 1, 50), ("timeout_seconds", 1, 30), ("requests_per_minute", 1, 60)):
        value = config.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or not minimum <= value <= maximum:
            violations.append(_violation(field, f"{field} must be an integer from {minimum} through {maximum}"))
    for field in ("domain_allowlist", "domain_denylist"):
        value = config.get(field)
        if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
            violations.append(_violation(field, f"{field} must be a list of non-empty domain names"))
    for field in ("audit_queries", "redact_credentials_in_logs"):
        if config.get(field) is not True:
            violations.append(_violation(field, f"{field} must remain true"))
    return _result(violations)


def explicit_opt_in_requirements(config: Mapping[str, Any], operator_confirmed: bool) -> dict[str, Any]:
    """Describe the future two-key enablement gate without enabling execution."""
    configured = all(config.get(field) is True for field in ("live_search_enabled", "network_access_allowed", "provider_clients_enabled"))
    allowed = configured and operator_confirmed and config.get("candidate_only_output_required") is True
    return {"configured_opt_in": configured, "operator_confirmed": operator_confirmed, "requirements_satisfied": allowed, "provider_execution_allowed_in_this_step": False}


def _violation(field: str, message: str) -> dict[str, str]: return {"field": field, "message": message}
def _result(violations: list[dict[str, str]]) -> dict[str, Any]: return {"status": "passed" if not violations else "failed", "passed": not violations, "violations": violations}
