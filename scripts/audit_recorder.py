"""Append-only Audit Event foundation for the Evidence BOM MVP."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from scripts.object_store import ObjectStoreError, create_object, read_object


AUDIT_STORE = "audit"
AUDIT_OBJECT_TYPE = "Audit Event"
REQUIRED_AUDIT_FIELDS = (
    "object_type",
    "object_id",
    "status",
    "audited_object",
    "audited_object_type",
    "event",
    "prior_state",
    "resulting_state",
    "trigger",
    "reason",
    "ordering_information",
)


class AuditRecorderError(ValueError):
    """Raised when an audit event violates append-only audit conventions."""


def append_audit_event(root: Path | str, event_data: Mapping[str, Any]) -> dict[str, Any]:
    """Append a new Audit Event without modifying any existing event file."""
    validated = validate_audit_event(event_data, root=root)
    audit_id = validated["object_id"]
    event_path = _audit_event_path(root, audit_id)
    if event_path.exists():
        raise AuditRecorderError("audit event already exists")

    try:
        return create_object(root, AUDIT_STORE, audit_id, validated)
    except ObjectStoreError as error:
        raise AuditRecorderError(str(error)) from error


def read_audit_event(root: Path | str, audit_id: str) -> dict[str, Any]:
    """Read and validate a single Audit Event."""
    try:
        event = read_object(root, AUDIT_STORE, audit_id)
    except ObjectStoreError as error:
        raise AuditRecorderError(str(error)) from error
    return validate_audit_event(event, root=root)


def list_audit_events(root: Path | str) -> list[dict[str, Any]]:
    """Return Audit Events ordered for replay preparation."""
    audit_dir = Path(root) / "stores" / AUDIT_STORE
    if not audit_dir.exists():
        return []

    events = [
        read_audit_event(root, path.stem)
        for path in sorted(audit_dir.glob("*.json"))
        if path.is_file()
    ]
    return sorted(events, key=_ordering_key)


def validate_audit_event(
    event_data: Mapping[str, Any],
    root: Path | str = ".",
) -> dict[str, Any]:
    """Validate an Audit Event without writing it."""
    if not isinstance(event_data, Mapping):
        raise AuditRecorderError("audit event must be a mapping")

    missing = [field for field in REQUIRED_AUDIT_FIELDS if field not in event_data]
    if missing:
        raise AuditRecorderError(f"missing required audit field: {missing[0]}")

    if event_data["object_type"] != AUDIT_OBJECT_TYPE:
        raise AuditRecorderError("object_type must be Audit Event")

    audit_id = event_data["object_id"]
    _validate_audit_id(audit_id)

    try:
        create_candidate = dict(event_data)
        # Reuse object-store validation through a non-writing path where possible.
        from scripts.object_store import _validate_object_data

        return _validate_object_data(root, AUDIT_STORE, audit_id, create_candidate)
    except ObjectStoreError as error:
        raise AuditRecorderError(str(error)) from error


def _ordering_key(event: Mapping[str, Any]) -> tuple[int, float | str, str]:
    ordering = event["ordering_information"]
    audit_id = str(event["object_id"])
    if isinstance(ordering, bool):
        return (1, str(ordering), audit_id)
    if isinstance(ordering, (int, float)):
        return (0, float(ordering), audit_id)
    return (1, str(ordering), audit_id)


def _audit_event_path(root: Path | str, audit_id: str) -> Path:
    _validate_audit_id(audit_id)
    return Path(root) / "stores" / AUDIT_STORE / f"{audit_id}.json"


def _validate_audit_id(audit_id: Any) -> None:
    if not isinstance(audit_id, str) or not audit_id:
        raise AuditRecorderError("object_id must be a non-empty string")
    if audit_id in {".", ".."}:
        raise AuditRecorderError("object_id cannot be a path segment")
    if "/" in audit_id or "\\" in audit_id:
        raise AuditRecorderError("object_id cannot contain path separators")
    if audit_id.startswith("."):
        raise AuditRecorderError("object_id cannot be hidden path syntax")
