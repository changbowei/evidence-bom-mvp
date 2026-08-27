"""Text extraction artifact handling for the Evidence BOM MVP."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.source_registry import (
    SourceRegistryError,
    can_source_produce_evidence,
    read_source,
)


ARTIFACT_TYPE = "extracted_text"
TEXT_MODALITY = "text"
TEXT_LIKE_SUFFIXES = {".txt", ".md", ".csv"}


class TextExtractionError(ValueError):
    """Raised when text extraction artifact handling fails."""


def extract_text(root: Path | str, source_id: str) -> dict[str, Any]:
    """Create an extracted text artifact from an eligible Source."""
    root_path = Path(root)
    source = _read_source(root_path, source_id)
    if not can_extract_source(root_path, source_id):
        result = {
            "extraction_status": "blocked",
            "source_id": source_id,
            "source_status": source.get("status"),
        }
        _append_audit(
            root_path,
            audited_object=source_id,
            audited_object_type="Source",
            event="text_extraction_blocked",
            prior_state=source,
            resulting_state=result,
            reason="Source is not qualified or limited for extraction.",
        )
        raise TextExtractionError("source is not eligible for text extraction")

    source_file = root_path / source["file_reference"]
    artifact_id = _next_artifact_id(root_path, source_id)
    extracted_dir = root_path / "extracted"
    extracted_dir.mkdir(parents=True, exist_ok=True)
    content_path = extracted_dir / f"{artifact_id}.txt"
    metadata_path = extracted_dir / f"{artifact_id}.json"

    if source_file.suffix.lower() in TEXT_LIKE_SUFFIXES:
        content = source_file.read_text(encoding="utf-8", errors="replace")
        content_path.write_text(content, encoding="utf-8")
        metadata = _artifact_metadata(
            artifact_id=artifact_id,
            source=source,
            status="succeeded",
            content_file=content_path.relative_to(root_path).as_posix(),
            limitation="",
        )
        event = "text_extraction_created"
        reason = "Text-like source copied to extracted text artifact."
    else:
        content_path.write_text("", encoding="utf-8")
        metadata = _artifact_metadata(
            artifact_id=artifact_id,
            source=source,
            status="unreadable",
            content_file=content_path.relative_to(root_path).as_posix(),
            limitation="Parsing is not implemented for this source file type.",
        )
        event = "text_extraction_failed"
        reason = metadata["limitation"]

    metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _append_audit(
        root_path,
        audited_object=artifact_id,
        audited_object_type="Extracted Artifact",
        event=event,
        prior_state={"artifact_id": artifact_id, "extraction_status": "not_created"},
        resulting_state=metadata,
        reason=reason,
    )
    return metadata


def read_extracted_artifact(root: Path | str, artifact_id: str) -> dict[str, Any]:
    """Read extracted artifact metadata."""
    _validate_artifact_id(artifact_id)
    path = Path(root) / "extracted" / f"{artifact_id}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def list_extracted_artifacts(root: Path | str) -> list[str]:
    """List extracted artifact ids."""
    extracted_dir = Path(root) / "extracted"
    if not extracted_dir.exists():
        return []
    return sorted(path.stem for path in extracted_dir.glob("*.json") if path.is_file())


def can_extract_source(root: Path | str, source_id: str) -> bool:
    """Return whether a Source may produce an extracted artifact."""
    try:
        return can_source_produce_evidence(root, source_id)
    except SourceRegistryError:
        return False


def _read_source(root: Path, source_id: str) -> dict[str, Any]:
    try:
        return read_source(root, source_id)
    except SourceRegistryError as error:
        raise TextExtractionError(str(error)) from error


def _artifact_metadata(
    artifact_id: str,
    source: dict[str, Any],
    status: str,
    content_file: str,
    limitation: str,
) -> dict[str, Any]:
    return {
        "artifact_id": artifact_id,
        "artifact_type": ARTIFACT_TYPE,
        "source_id": source["object_id"],
        "source_reference": source["file_reference"],
        "extraction_status": status,
        "content_file": content_file,
        "modality": TEXT_MODALITY,
        "limitation": limitation,
        "created_from_source_status": source["status"],
    }


def _append_audit(
    root: Path,
    audited_object: str,
    audited_object_type: str,
    event: str,
    prior_state: dict[str, Any],
    resulting_state: dict[str, Any],
    reason: str,
) -> None:
    audit_id, ordering = _next_audit_id(root, audited_object, event)
    try:
        append_audit_event(
            root,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": audited_object,
                "audited_object_type": audited_object_type,
                "event": event,
                "prior_state": prior_state,
                "resulting_state": resulting_state,
                "trigger": "text_extractor",
                "reason": reason,
                "ordering_information": ordering,
                "component": "text_extractor",
            },
        )
    except AuditRecorderError as error:
        raise TextExtractionError(str(error)) from error


def _next_artifact_id(root: Path, source_id: str) -> str:
    extracted_dir = root / "extracted"
    extracted_dir.mkdir(parents=True, exist_ok=True)
    safe_id = _safe_filename_part(source_id)
    sequence = len(list(extracted_dir.glob("*.json"))) + 1
    while True:
        artifact_id = f"artifact_{safe_id}_{sequence:06d}"
        if not (extracted_dir / f"{artifact_id}.json").exists():
            return artifact_id
        sequence += 1


def _next_audit_id(root: Path, audited_object: str, event: str) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_id = _safe_filename_part(audited_object)
    while True:
        audit_id = f"audit_{safe_id}_{event}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _validate_artifact_id(artifact_id: str) -> None:
    if not isinstance(artifact_id, str) or not artifact_id:
        raise TextExtractionError("artifact_id must be a non-empty string")
    if artifact_id in {".", ".."}:
        raise TextExtractionError("artifact_id cannot be a path segment")
    if "/" in artifact_id or "\\" in artifact_id:
        raise TextExtractionError("artifact_id cannot contain path separators")
    if artifact_id.startswith("."):
        raise TextExtractionError("artifact_id cannot be hidden path syntax")


def _safe_filename_part(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
    return cleaned.strip("_") or "artifact"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create and list extracted text artifacts.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    extract_parser = subparsers.add_parser("extract-text")
    extract_parser.add_argument("--root", default=".")
    extract_parser.add_argument("--source-id", required=True)

    list_parser = subparsers.add_parser("list-extracted")
    list_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "extract-text":
            result = extract_text(args.root, args.source_id)
        else:
            result = list_extracted_artifacts(args.root)
    except TextExtractionError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
