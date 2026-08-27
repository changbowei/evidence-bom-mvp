"""Evidence object creation from extracted text artifacts."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Mapping

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object
from scripts.text_extractor import TextExtractionError, read_extracted_artifact


EVIDENCE_STORE = "evidence"
EVIDENCE_OBJECT_TYPE = "Evidence"
REQUIRED_EVIDENCE_FIELDS = (
    "object_type",
    "object_id",
    "status",
    "evidence_identity",
    "source_id",
    "source_reference",
    "extracted_artifact_id",
    "source_location",
    "modality",
    "content",
    "directness",
    "quality",
    "applicability_context",
    "supported_claims",
)
UNUSABLE_ARTIFACT_STATUSES = {"failed", "unreadable"}


class EvidenceCreatorError(ValueError):
    """Raised when Evidence creation violates MVP conventions."""


def create_evidence(
    root: Path | str,
    evidence_id: str,
    artifact_id: str,
    source_location: str,
    content: str,
    directness: str,
    quality: str,
    applicability_context: str = "unknown",
    modality: str = "text",
    status: str = "candidate",
    allow_from_unreadable: bool = False,
) -> dict[str, Any]:
    """Create an Evidence object linked to an extracted artifact and Source."""
    root_path = Path(root)
    _validate_object_id(evidence_id, "evidence_id")
    if not _has_text(artifact_id):
        raise EvidenceCreatorError("artifact_id is required")

    artifact = _read_artifact(root_path, artifact_id)
    extraction_status = str(artifact.get("extraction_status", "")).lower()
    if extraction_status in UNUSABLE_ARTIFACT_STATUSES and not allow_from_unreadable:
        raise EvidenceCreatorError("extracted artifact is not usable for Evidence creation")

    source_id = artifact.get("source_id")
    source_reference = artifact.get("source_reference")
    if not _has_text(source_id):
        raise EvidenceCreatorError("extracted artifact is missing source_id")
    if not _has_text(source_reference):
        raise EvidenceCreatorError("extracted artifact is missing source_reference")

    evidence = {
        "object_type": EVIDENCE_OBJECT_TYPE,
        "object_id": evidence_id,
        "status": status,
        "evidence_identity": evidence_id,
        "source_id": source_id,
        "source_reference": source_reference,
        "extracted_artifact_id": artifact_id,
        "source_location": source_location,
        "modality": modality,
        "content": content,
        "directness": directness,
        "quality": quality,
        "applicability_context": applicability_context,
        "supported_claims": [],
    }
    validated = validate_evidence_object(evidence, root=root_path)

    try:
        created = create_object(root_path, EVIDENCE_STORE, evidence_id, validated)
        append_audit_event(
            root_path,
            _audit_event(
                root_path,
                evidence_id,
                prior_state={"object_id": evidence_id, "status": "not_created"},
                resulting_state=created,
            ),
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise EvidenceCreatorError(str(error)) from error
    return created


def read_evidence(root: Path | str, evidence_id: str) -> dict[str, Any]:
    """Read an Evidence object from the Evidence Store."""
    _validate_object_id(evidence_id, "evidence_id")
    try:
        evidence = read_object(root, EVIDENCE_STORE, evidence_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise EvidenceCreatorError(str(error)) from error
    return validate_evidence_object(evidence, root=root)


def list_evidence(root: Path | str) -> list[str]:
    """List Evidence object ids."""
    try:
        return list_objects(root, EVIDENCE_STORE)
    except ObjectStoreError as error:
        raise EvidenceCreatorError(str(error)) from error


def validate_evidence_object(
    evidence_data: Mapping[str, Any],
    root: Path | str = ".",
) -> dict[str, Any]:
    """Validate an Evidence object without writing it."""
    if not isinstance(evidence_data, Mapping):
        raise EvidenceCreatorError("Evidence object must be a mapping")

    missing = [field for field in REQUIRED_EVIDENCE_FIELDS if field not in evidence_data]
    if missing:
        raise EvidenceCreatorError(f"missing required Evidence field: {missing[0]}")

    if evidence_data["object_type"] != EVIDENCE_OBJECT_TYPE:
        raise EvidenceCreatorError("object_type must be Evidence")

    evidence_id = evidence_data["object_id"]
    _validate_object_id(evidence_id, "evidence_id")

    for field in (
        "source_id",
        "source_reference",
        "extracted_artifact_id",
        "source_location",
        "modality",
        "content",
        "directness",
        "quality",
    ):
        if not _has_text(evidence_data.get(field)):
            raise EvidenceCreatorError(f"{field} is required")

    if _is_citation_only(str(evidence_data["content"])):
        raise EvidenceCreatorError("Evidence content cannot be citation-only")

    if not isinstance(evidence_data.get("supported_claims"), list):
        raise EvidenceCreatorError("supported_claims must be a list")

    try:
        from scripts.object_store import _validate_object_data

        return _validate_object_data(root, EVIDENCE_STORE, evidence_id, dict(evidence_data))
    except ObjectStoreError as error:
        raise EvidenceCreatorError(str(error)) from error


def _read_artifact(root: Path, artifact_id: str) -> dict[str, Any]:
    _validate_object_id(artifact_id, "artifact_id")
    try:
        artifact = read_extracted_artifact(root, artifact_id)
    except (FileNotFoundError, json.JSONDecodeError, TextExtractionError) as error:
        raise EvidenceCreatorError("extracted artifact does not exist") from error
    if not isinstance(artifact, dict):
        raise EvidenceCreatorError("extracted artifact metadata must be an object")
    return artifact


def _audit_event(
    root: Path,
    evidence_id: str,
    prior_state: dict[str, Any],
    resulting_state: dict[str, Any],
) -> dict[str, Any]:
    audit_id, ordering = _next_audit_id(root, evidence_id, "evidence_created")
    return {
        "object_type": "Audit Event",
        "object_id": audit_id,
        "status": "recorded",
        "audited_object": evidence_id,
        "audited_object_type": EVIDENCE_OBJECT_TYPE,
        "event": "evidence_created",
        "prior_state": prior_state,
        "resulting_state": resulting_state,
        "trigger": "evidence_creator",
        "reason": "Evidence object created from extracted artifact.",
        "ordering_information": ordering,
        "component": "evidence_creator",
    }


def _next_audit_id(root: Path, evidence_id: str, event: str) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_id = _safe_filename_part(evidence_id)
    while True:
        audit_id = f"audit_{safe_id}_{event}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _is_citation_only(content: str) -> bool:
    normalized = " ".join(content.strip().lower().split())
    if normalized in {"citation only", "reference only"}:
        return True
    return bool(
        re.fullmatch(r"(page|p\.)\s*\d+", normalized)
        or re.fullmatch(r"see\s+(page|p\.)\s*\d+", normalized)
    )


def _validate_object_id(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value:
        raise EvidenceCreatorError(f"{field_name} must be a non-empty string")
    if value in {".", ".."}:
        raise EvidenceCreatorError(f"{field_name} cannot be a path segment")
    if "/" in value or "\\" in value:
        raise EvidenceCreatorError(f"{field_name} cannot contain path separators")
    if value.startswith("."):
        raise EvidenceCreatorError(f"{field_name} cannot be hidden path syntax")


def _safe_filename_part(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
    return cleaned.strip("_") or "evidence"


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create and list Evidence objects.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser("create-evidence")
    create_parser.add_argument("--root", default=".")
    create_parser.add_argument("--evidence-id", required=True)
    create_parser.add_argument("--artifact-id", required=True)
    create_parser.add_argument("--source-location", required=True)
    create_parser.add_argument("--content", required=True)
    create_parser.add_argument("--directness", required=True)
    create_parser.add_argument("--quality", required=True)
    create_parser.add_argument("--applicability-context", default="unknown")
    create_parser.add_argument("--modality", default="text")
    create_parser.add_argument("--status", default="candidate")
    create_parser.add_argument("--allow-from-unreadable", action="store_true")

    list_parser = subparsers.add_parser("list-evidence")
    list_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "create-evidence":
            result = create_evidence(
                root=args.root,
                evidence_id=args.evidence_id,
                artifact_id=args.artifact_id,
                source_location=args.source_location,
                content=args.content,
                directness=args.directness,
                quality=args.quality,
                applicability_context=args.applicability_context,
                modality=args.modality,
                status=args.status,
                allow_from_unreadable=args.allow_from_unreadable,
            )
        else:
            result = list_evidence(args.root)
    except EvidenceCreatorError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
