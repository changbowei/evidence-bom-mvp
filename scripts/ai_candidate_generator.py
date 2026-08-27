"""Mock AI-assisted candidate packet generation for the Evidence BOM MVP."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object
from scripts.text_extractor import TextExtractionError, read_extracted_artifact


LIFECYCLE_STORE = "lifecycle"
LIFECYCLE_OBJECT_TYPE = "Candidate Lifecycle"
MOCK_PROVIDER = "mock"
ALLOWED_PROVIDERS = {MOCK_PROVIDER}
ALLOWED_CANDIDATE_TYPES = {
    "evidence_candidate",
    "claim_candidate",
    "material_claim_candidate",
    "conflict_candidate",
}
DISALLOWED_CANDIDATE_TYPES = {
    "bom_item_final",
    "final" + "_bom",
    "selected" + "_process",
    "manufacturing" + "_feasibility",
}
REQUIRED_PACKET_FIELDS = (
    "object_type",
    "object_id",
    "status",
    "lifecycle_target",
    "current_state",
    "previous_state",
    "resulting_state",
    "transition_reason",
    "candidate_type",
    "candidates",
    "provider",
    "validation_status",
    "audit_event",
)
REQUIRED_EVIDENCE_CANDIDATE_FIELDS = (
    "source_artifact_reference",
    "proposed_source_location",
    "proposed_content",
    "modality",
    "directness",
    "quality",
    "applicability_context",
    "candidate_status",
)
REQUIRED_CLAIM_CANDIDATE_FIELDS = (
    "proposed_claim_statement",
    "proposed_claim_type",
    "proposed_target_object",
    "proposed_target_field_or_relation",
    "proposed_claim_value",
    "proposed_supporting_evidence",
    "proposed_applicability",
    "candidate_status",
)
SOURCE_EXPLICIT_PROCESS_CLAIM_TYPE = "source-explicit process-related"


class AiCandidateGeneratorError(ValueError):
    """Raised when candidate generation violates MVP boundaries."""


def propose_evidence_candidates(
    root: Path | str,
    artifact_id: str,
    provider: str = MOCK_PROVIDER,
) -> list[dict[str, Any]]:
    """Return deterministic Evidence candidate structures from extracted text."""
    _validate_provider(provider)
    artifact = _read_artifact(root, artifact_id)
    if artifact.get("extraction_status") != "succeeded":
        raise AiCandidateGeneratorError("extracted artifact is not readable for candidate generation")

    content = _artifact_text(root, artifact)
    first_line = _first_non_empty_line(content)
    if not first_line:
        raise AiCandidateGeneratorError("extracted artifact has no text content")

    return [
        {
            "candidate_kind": "evidence_candidate",
            "source_artifact_reference": artifact_id,
            "source_id": artifact.get("source_id"),
            "source_reference": artifact.get("source_reference"),
            "proposed_source_location": "extracted text line 1",
            "proposed_content": first_line,
            "modality": artifact.get("modality", "text"),
            "directness": "candidate_direct",
            "quality": "candidate_clear",
            "applicability_context": "unknown",
            "candidate_status": "proposed",
            "conversion_target": "stores/evidence via evidence_creator",
        }
    ]


def propose_claim_candidates(
    root: Path | str,
    evidence_id: str,
    provider: str = MOCK_PROVIDER,
) -> list[dict[str, Any]]:
    """Return deterministic Claim candidate structures from an Evidence object."""
    _validate_provider(provider)
    evidence = _read_evidence(root, evidence_id)
    content = str(evidence.get("content", "")).strip()
    if not content:
        raise AiCandidateGeneratorError("Evidence content is required for Claim candidates")

    claim_type = "item_existence"
    target_field = "item_existence"
    claim_value = _mock_claim_value(content)
    if _contains_source_explicit_process_text(content):
        claim_type = SOURCE_EXPLICIT_PROCESS_CLAIM_TYPE
        target_field = SOURCE_EXPLICIT_PROCESS_CLAIM_TYPE
        claim_value = content

    return [
        {
            "candidate_kind": "claim_candidate",
            "proposed_claim_statement": content,
            "proposed_claim_type": claim_type,
            "proposed_target_object": "target_device",
            "proposed_target_field_or_relation": target_field,
            "proposed_claim_value": claim_value,
            "proposed_supporting_evidence": [evidence_id],
            "proposed_applicability": evidence.get("applicability_context", "unknown"),
            "candidate_status": "proposed",
            "confidence_suggestion": "candidate_support_visible",
            "conversion_target": "stores/claim via claim_creator",
        }
    ]


def write_candidate_packet(
    root: Path | str,
    packet_id: str,
    candidates: Sequence[Mapping[str, Any]],
    provider: str = MOCK_PROVIDER,
) -> dict[str, Any]:
    """Write a Candidate Lifecycle packet without creating Evidence, Claim, or BOM objects."""
    root_path = Path(root)
    _validate_object_id(packet_id, "packet_id")
    _validate_provider(provider)
    candidate_list = [dict(candidate) for candidate in candidates]
    if not candidate_list:
        raise AiCandidateGeneratorError("candidate packet requires candidates")

    candidate_type = _packet_candidate_type(candidate_list)
    lifecycle_target = _packet_lifecycle_target(candidate_list)
    audit_id, ordering = _next_audit_id(root_path, packet_id)
    packet = {
        "object_type": LIFECYCLE_OBJECT_TYPE,
        "object_id": packet_id,
        "status": "candidate_generated",
        "lifecycle_target": lifecycle_target,
        "current_state": "candidate_generated",
        "previous_state": "not_generated",
        "resulting_state": "candidate_packet_available",
        "transition_reason": "Mock provider generated candidate packet for later validation and review.",
        "candidate_type": candidate_type,
        "candidates": candidate_list,
        "provider": provider,
        "validation_status": "validated_candidate_packet",
        "audit_event": audit_id,
    }
    validated = validate_candidate_packet(root_path, packet)
    packet_path = root_path / "stores" / LIFECYCLE_STORE / f"{packet_id}.json"
    if packet_path.exists():
        raise AiCandidateGeneratorError("candidate packet already exists")

    try:
        created = create_object(root_path, LIFECYCLE_STORE, packet_id, validated)
        append_audit_event(
            root_path,
            _audit_event(
                packet_id,
                audit_id,
                ordering,
                resulting_state=created,
                reason="Candidate packet generated by deterministic mock provider.",
            ),
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise AiCandidateGeneratorError(str(error)) from error
    return created


def validate_candidate_packet(root: Path | str, packet_data: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a candidate packet without converting candidates into knowledge objects."""
    if not isinstance(packet_data, Mapping):
        raise AiCandidateGeneratorError("candidate packet must be a mapping")
    missing = [field for field in REQUIRED_PACKET_FIELDS if field not in packet_data]
    if missing:
        raise AiCandidateGeneratorError(f"missing candidate packet field: {missing[0]}")
    if packet_data["object_type"] != LIFECYCLE_OBJECT_TYPE:
        raise AiCandidateGeneratorError("object_type must be Candidate Lifecycle")
    packet_id = packet_data["object_id"]
    _validate_object_id(packet_id, "packet_id")
    if packet_data["status"] != "candidate_generated":
        raise AiCandidateGeneratorError("candidate packet status must be candidate_generated")
    if packet_data["provider"] not in ALLOWED_PROVIDERS:
        raise AiCandidateGeneratorError("only mock provider is supported")
    candidate_type = packet_data["candidate_type"]
    if candidate_type in DISALLOWED_CANDIDATE_TYPES:
        raise AiCandidateGeneratorError("candidate_type is not allowed")
    if candidate_type not in ALLOWED_CANDIDATE_TYPES:
        raise AiCandidateGeneratorError("unsupported candidate_type")
    for field in ("lifecycle_target", "current_state", "previous_state", "resulting_state", "transition_reason", "validation_status", "audit_event"):
        if not _has_text(packet_data.get(field)):
            raise AiCandidateGeneratorError(f"{field} is required")
    _validate_object_id(str(packet_data["audit_event"]), "audit_event")

    candidates = packet_data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise AiCandidateGeneratorError("candidates must be a non-empty list")
    for candidate in candidates:
        _validate_candidate(root, candidate_type, candidate)

    try:
        from scripts.object_store import _validate_object_data

        return _validate_object_data(root, LIFECYCLE_STORE, str(packet_id), dict(packet_data))
    except ObjectStoreError as error:
        raise AiCandidateGeneratorError(str(error)) from error


def list_candidate_packets(root: Path | str) -> list[str]:
    """List Candidate Lifecycle packet ids generated by this module."""
    packet_ids = []
    try:
        lifecycle_ids = list_objects(root, LIFECYCLE_STORE)
    except ObjectStoreError as error:
        raise AiCandidateGeneratorError(str(error)) from error
    for object_id in lifecycle_ids:
        path = Path(root) / "stores" / LIFECYCLE_STORE / f"{object_id}.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if data.get("status") == "candidate_generated" and data.get("candidate_type") in ALLOWED_CANDIDATE_TYPES:
            packet_ids.append(object_id)
    return sorted(packet_ids)


def _validate_candidate(root: Path | str, candidate_type: str, candidate: Any) -> None:
    if not isinstance(candidate, Mapping):
        raise AiCandidateGeneratorError("candidate must be a mapping")
    if candidate_type == "evidence_candidate":
        _validate_evidence_candidate(candidate)
    elif candidate_type in {"claim_candidate", "material_claim_candidate"}:
        _validate_claim_candidate(root, candidate, material_only=candidate_type == "material_claim_candidate")
    elif candidate_type == "conflict_candidate":
        _validate_conflict_candidate(candidate)
    else:
        raise AiCandidateGeneratorError("unsupported candidate_type")


def _validate_evidence_candidate(candidate: Mapping[str, Any]) -> None:
    if candidate.get("object_type") == "Evidence":
        raise AiCandidateGeneratorError("Evidence candidates must not be Evidence objects")
    missing = [field for field in REQUIRED_EVIDENCE_CANDIDATE_FIELDS if field not in candidate]
    if missing:
        raise AiCandidateGeneratorError(f"missing Evidence candidate field: {missing[0]}")
    for field in REQUIRED_EVIDENCE_CANDIDATE_FIELDS:
        if not _has_text(candidate.get(field)):
            raise AiCandidateGeneratorError(f"{field} is required")


def _validate_claim_candidate(
    root: Path | str,
    candidate: Mapping[str, Any],
    material_only: bool,
) -> None:
    if candidate.get("object_type") == "Claim":
        raise AiCandidateGeneratorError("Claim candidates must not be Claim objects")
    missing = [field for field in REQUIRED_CLAIM_CANDIDATE_FIELDS if field not in candidate]
    if missing:
        raise AiCandidateGeneratorError(f"missing Claim candidate field: {missing[0]}")
    for field in (
        "proposed_claim_statement",
        "proposed_claim_type",
        "proposed_target_object",
        "proposed_target_field_or_relation",
        "proposed_claim_value",
        "proposed_applicability",
        "candidate_status",
    ):
        if not _has_text(candidate.get(field)):
            raise AiCandidateGeneratorError(f"{field} is required")
    supporting = candidate.get("proposed_supporting_evidence")
    if not isinstance(supporting, list) or not supporting:
        raise AiCandidateGeneratorError("Claim candidate requires proposed supporting Evidence")
    if material_only and not str(candidate["proposed_claim_type"]).startswith("material"):
        raise AiCandidateGeneratorError("material Claim candidate requires material claim type")
    if candidate["proposed_claim_type"] == SOURCE_EXPLICIT_PROCESS_CLAIM_TYPE:
        if not _supporting_evidence_has_explicit_process_text(root, supporting):
            raise AiCandidateGeneratorError("source-explicit process-related candidate requires explicit source text")


def _validate_conflict_candidate(candidate: Mapping[str, Any]) -> None:
    if candidate.get("object_type") == "Conflict":
        raise AiCandidateGeneratorError("Conflict candidates must not be Conflict objects")
    for field in ("candidate_status", "conflicting_claim_candidates", "conflict_reason"):
        if field not in candidate:
            raise AiCandidateGeneratorError(f"missing Conflict candidate field: {field}")
    if not _has_text(candidate.get("candidate_status")) or not _has_text(candidate.get("conflict_reason")):
        raise AiCandidateGeneratorError("Conflict candidate status and reason are required")
    if not isinstance(candidate.get("conflicting_claim_candidates"), list) or not candidate["conflicting_claim_candidates"]:
        raise AiCandidateGeneratorError("Conflict candidate requires conflicting candidate references")


def _supporting_evidence_has_explicit_process_text(root: Path | str, evidence_ids: Sequence[Any]) -> bool:
    for evidence_id in evidence_ids:
        if not isinstance(evidence_id, str):
            continue
        try:
            evidence = _read_evidence(root, evidence_id)
        except AiCandidateGeneratorError:
            continue
        if _contains_source_explicit_process_text(str(evidence.get("content", ""))):
            return True
    return False


def _packet_candidate_type(candidates: Sequence[Mapping[str, Any]]) -> str:
    kinds = {candidate.get("candidate_kind") for candidate in candidates}
    if len(kinds) != 1:
        raise AiCandidateGeneratorError("candidate packet must contain one candidate type")
    candidate_type = next(iter(kinds))
    if not isinstance(candidate_type, str):
        raise AiCandidateGeneratorError("candidate_kind is required")
    if candidate_type in DISALLOWED_CANDIDATE_TYPES:
        raise AiCandidateGeneratorError("candidate type is not allowed")
    return candidate_type


def _packet_lifecycle_target(candidates: Sequence[Mapping[str, Any]]) -> str:
    first = candidates[0]
    for field in ("source_artifact_reference", "proposed_supporting_evidence", "lifecycle_target"):
        value = first.get(field)
        if isinstance(value, str) and value.strip():
            return value
        if isinstance(value, list) and value and isinstance(value[0], str):
            return value[0]
    return "candidate_generation"


def _read_artifact(root: Path | str, artifact_id: str) -> dict[str, Any]:
    _validate_object_id(artifact_id, "artifact_id")
    try:
        artifact = read_extracted_artifact(root, artifact_id)
    except (FileNotFoundError, json.JSONDecodeError, TextExtractionError) as error:
        raise AiCandidateGeneratorError("extracted artifact does not exist") from error
    if not isinstance(artifact, dict):
        raise AiCandidateGeneratorError("extracted artifact metadata must be an object")
    return artifact


def _read_evidence(root: Path | str, evidence_id: str) -> dict[str, Any]:
    _validate_object_id(evidence_id, "evidence_id")
    try:
        evidence = read_object(root, "evidence", evidence_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise AiCandidateGeneratorError("Evidence object does not exist") from error
    if evidence.get("object_type") != "Evidence":
        raise AiCandidateGeneratorError("supporting object must be Evidence")
    return evidence


def _artifact_text(root: Path | str, artifact: Mapping[str, Any]) -> str:
    content_file = artifact.get("content_file")
    if not _has_text(content_file):
        raise AiCandidateGeneratorError("extracted artifact content file is required")
    path = Path(root) / str(content_file)
    if not path.is_file():
        raise AiCandidateGeneratorError("extracted artifact content file is missing")
    return path.read_text(encoding="utf-8", errors="replace")


def _first_non_empty_line(content: str) -> str:
    for line in content.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return ""


def _mock_claim_value(content: str) -> str:
    normalized = content.strip().rstrip(".")
    marker = "includes a "
    lower = normalized.lower()
    if marker in lower:
        start = lower.index(marker) + len(marker)
        return normalized[start:].strip() or normalized
    return normalized


def _contains_source_explicit_process_text(content: str) -> bool:
    return SOURCE_EXPLICIT_PROCESS_CLAIM_TYPE in content


def _audit_event(
    packet_id: str,
    audit_id: str,
    ordering: int,
    resulting_state: Mapping[str, Any],
    reason: str,
) -> dict[str, Any]:
    return {
        "object_type": "Audit Event",
        "object_id": audit_id,
        "status": "recorded",
        "audited_object": packet_id,
        "audited_object_type": LIFECYCLE_OBJECT_TYPE,
        "event": "ai_candidate_packet_generated",
        "prior_state": {"object_id": packet_id, "status": "not_generated"},
        "resulting_state": dict(resulting_state),
        "trigger": "ai_candidate_generator",
        "reason": reason,
        "ordering_information": ordering,
        "component": "ai_candidate_generator",
    }


def _next_audit_id(root: Path, packet_id: str) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_id = _safe_filename_part(packet_id)
    while True:
        audit_id = f"audit_{safe_id}_candidate_packet_generated_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _validate_provider(provider: str) -> None:
    if provider not in ALLOWED_PROVIDERS:
        raise AiCandidateGeneratorError("only mock provider is supported")


def _validate_object_id(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value:
        raise AiCandidateGeneratorError(f"{field_name} must be a non-empty string")
    if value in {".", ".."}:
        raise AiCandidateGeneratorError(f"{field_name} cannot be a path segment")
    if "/" in value or "\\" in value:
        raise AiCandidateGeneratorError(f"{field_name} cannot contain path separators")
    if value.startswith("."):
        raise AiCandidateGeneratorError(f"{field_name} cannot be hidden path syntax")


def _safe_filename_part(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
    return cleaned.strip("_") or "candidate_packet"


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate mock AI-assisted candidate packets.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    evidence_parser = subparsers.add_parser("propose-evidence-candidates")
    evidence_parser.add_argument("--root", default=".")
    evidence_parser.add_argument("--artifact-id", required=True)
    evidence_parser.add_argument("--packet-id", required=True)
    evidence_parser.add_argument("--provider", default=MOCK_PROVIDER)

    claim_parser = subparsers.add_parser("propose-claim-candidates")
    claim_parser.add_argument("--root", default=".")
    claim_parser.add_argument("--evidence-id", required=True)
    claim_parser.add_argument("--packet-id", required=True)
    claim_parser.add_argument("--provider", default=MOCK_PROVIDER)

    list_parser = subparsers.add_parser("list-candidate-packets")
    list_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "propose-evidence-candidates":
            candidates = propose_evidence_candidates(args.root, args.artifact_id, provider=args.provider)
            result: Any = write_candidate_packet(args.root, args.packet_id, candidates, provider=args.provider)
        elif args.command == "propose-claim-candidates":
            candidates = propose_claim_candidates(args.root, args.evidence_id, provider=args.provider)
            result = write_candidate_packet(args.root, args.packet_id, candidates, provider=args.provider)
        else:
            result = list_candidate_packets(args.root)
    except AiCandidateGeneratorError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
