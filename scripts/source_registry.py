"""Manual Source registration and qualification for the Evidence BOM MVP."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object


SOURCE_STORE = "source"
SOURCE_OBJECT_TYPE = "Source"
INITIAL_SOURCE_STATUS = "candidate"
ALLOWED_SOURCE_STATUSES = {
    "candidate",
    "qualified",
    "excluded",
    "limited",
    "review_required",
    "superseded",
}
EVIDENCE_READY_STATUSES = {"qualified", "limited"}


class SourceRegistryError(ValueError):
    """Raised when Source registration or qualification fails."""


def add_source(
    root: Path | str,
    source_id: str,
    file_path: Path | str,
    source_type: str,
    target_device_context: str,
    applicability: str = "unknown",
    source_quality_note: str = "",
    source_origin: str = "",
    source_context: str = "",
) -> dict[str, Any]:
    """Register a raw Source file without parsing or extracting content."""
    root_path = Path(root)
    _validate_source_id(source_id)
    input_file = _resolve_input_file(root_path, file_path)
    if not input_file.is_file():
        raise SourceRegistryError("source file does not exist")
    if not _has_text(source_type):
        raise SourceRegistryError("source_type is required")
    if not _has_text(target_device_context):
        raise SourceRegistryError("target_device_context is required")

    store_path = root_path / "stores" / SOURCE_STORE / f"{source_id}.json"
    if store_path.exists():
        raise SourceRegistryError("source already exists")

    copied_file = _copy_raw_source(root_path, source_id, input_file)
    source = {
        "object_type": SOURCE_OBJECT_TYPE,
        "object_id": source_id,
        "status": INITIAL_SOURCE_STATUS,
        "source_identity": source_id,
        "file_reference": copied_file.relative_to(root_path).as_posix(),
        "original_file_reference": input_file.as_posix(),
        "source_type": source_type,
        "source_origin": source_origin,
        "source_context": source_context,
        "target_device_context": target_device_context,
        "applicability": applicability,
        "source_quality_note": source_quality_note,
        "qualification_reason": "",
    }

    try:
        created = create_object(root_path, SOURCE_STORE, source_id, source)
        append_audit_event(
            root_path,
            _audit_event(
                root_path,
                source_id,
                "source_added",
                prior_state={"status": "not_registered"},
                resulting_state=created,
                reason="Source registered manually.",
            ),
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise SourceRegistryError(str(error)) from error
    return created


def read_source(root: Path | str, source_id: str) -> dict[str, Any]:
    """Read a Source object."""
    _validate_source_id(source_id)
    try:
        return read_object(root, SOURCE_STORE, source_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise SourceRegistryError(str(error)) from error


def list_sources(root: Path | str) -> list[str]:
    """List registered Source ids."""
    try:
        return list_objects(root, SOURCE_STORE)
    except ObjectStoreError as error:
        raise SourceRegistryError(str(error)) from error


def qualify_source(
    root: Path | str,
    source_id: str,
    status: str,
    reason: str,
    applicability: str | None = None,
    source_quality_note: str | None = None,
) -> dict[str, Any]:
    """Update Source qualification status and append an Audit Event."""
    if status not in ALLOWED_SOURCE_STATUSES:
        raise SourceRegistryError("invalid source status")
    if not _has_text(reason):
        raise SourceRegistryError("qualification reason is required")

    prior = read_source(root, source_id)
    updated = dict(prior)
    updated["status"] = status
    updated["qualification_reason"] = reason
    if applicability is not None:
        updated["applicability"] = applicability
    if source_quality_note is not None:
        updated["source_quality_note"] = source_quality_note

    try:
        result = create_object(root, SOURCE_STORE, source_id, updated)
        append_audit_event(
            root,
            _audit_event(
                root,
                source_id,
                "source_qualification_changed",
                prior_state=prior,
                resulting_state=result,
                reason=reason,
            ),
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise SourceRegistryError(str(error)) from error
    return result


def can_source_produce_evidence(root: Path | str, source_id: str) -> bool:
    """Return whether a Source may later produce Evidence."""
    source = read_source(root, source_id)
    return source.get("status") in EVIDENCE_READY_STATUSES


def _audit_event(
    root: Path | str,
    source_id: str,
    event: str,
    prior_state: dict[str, Any],
    resulting_state: dict[str, Any],
    reason: str,
) -> dict[str, Any]:
    audit_id, ordering = _next_audit_id(root, source_id, event)
    return {
        "object_type": "Audit Event",
        "object_id": audit_id,
        "status": "recorded",
        "audited_object": source_id,
        "audited_object_type": SOURCE_OBJECT_TYPE,
        "event": event,
        "prior_state": prior_state,
        "resulting_state": resulting_state,
        "trigger": "source_registry",
        "reason": reason,
        "ordering_information": ordering,
        "component": "source_registry",
    }


def _next_audit_id(root: Path | str, source_id: str, event: str) -> tuple[str, int]:
    audit_dir = Path(root) / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_id = _safe_filename_part(source_id)
    while True:
        audit_id = f"audit_{safe_id}_{event}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _copy_raw_source(root: Path, source_id: str, input_file: Path) -> Path:
    source_dir = root / "sources"
    source_dir.mkdir(parents=True, exist_ok=True)
    suffix = input_file.suffix if _is_safe_suffix(input_file.suffix) else ""
    target = source_dir / f"{_safe_filename_part(source_id)}{suffix}"
    if target.exists():
        raise SourceRegistryError("registered raw source file already exists")
    shutil.copy2(input_file, target)
    return target


def _resolve_input_file(root: Path, file_path: Path | str) -> Path:
    if file_path is None or not str(file_path).strip():
        raise SourceRegistryError("source file path is required")
    candidate = Path(file_path)
    if candidate.is_absolute():
        return candidate
    if candidate.exists():
        return candidate
    return root / candidate


def _validate_source_id(source_id: str) -> None:
    if not isinstance(source_id, str) or not source_id:
        raise SourceRegistryError("source_id must be a non-empty string")
    if source_id in {".", ".."}:
        raise SourceRegistryError("source_id cannot be a path segment")
    if "/" in source_id or "\\" in source_id:
        raise SourceRegistryError("source_id cannot contain path separators")
    if source_id.startswith("."):
        raise SourceRegistryError("source_id cannot be hidden path syntax")


def _safe_filename_part(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
    return cleaned.strip("_") or "source"


def _is_safe_suffix(suffix: str) -> bool:
    return suffix.startswith(".") and all(char.isalnum() or char in {"."} for char in suffix)


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Register and qualify local Sources.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    add_parser = subparsers.add_parser("add-source")
    add_parser.add_argument("--root", default=".")
    add_parser.add_argument("--source-id", required=True)
    add_parser.add_argument("--file", required=True)
    add_parser.add_argument("--source-type", required=True)
    add_parser.add_argument("--target-device-context", required=True)
    add_parser.add_argument("--applicability", default="unknown")
    add_parser.add_argument("--source-quality-note", default="")
    add_parser.add_argument("--source-origin", default="")
    add_parser.add_argument("--source-context", default="")

    qualify_parser = subparsers.add_parser("qualify-source")
    qualify_parser.add_argument("--root", default=".")
    qualify_parser.add_argument("--source-id", required=True)
    qualify_parser.add_argument("--status", required=True)
    qualify_parser.add_argument("--reason", required=True)
    qualify_parser.add_argument("--applicability")
    qualify_parser.add_argument("--source-quality-note")

    list_parser = subparsers.add_parser("list-sources")
    list_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)

    try:
        if args.command == "add-source":
            result = add_source(
                root=args.root,
                source_id=args.source_id,
                file_path=args.file,
                source_type=args.source_type,
                target_device_context=args.target_device_context,
                applicability=args.applicability,
                source_quality_note=args.source_quality_note,
                source_origin=args.source_origin,
                source_context=args.source_context,
            )
        elif args.command == "qualify-source":
            result = qualify_source(
                root=args.root,
                source_id=args.source_id,
                status=args.status,
                reason=args.reason,
                applicability=args.applicability,
                source_quality_note=args.source_quality_note,
            )
        else:
            result = list_sources(args.root)
    except SourceRegistryError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
