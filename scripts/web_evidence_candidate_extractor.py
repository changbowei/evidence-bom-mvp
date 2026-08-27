"""Extract candidate-only Evidence excerpts from qualified cached web Sources."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object
from scripts.web_source_qualification import can_web_source_produce_evidence_candidates


LIFECYCLE_STORE = "lifecycle"
LIFECYCLE_OBJECT_TYPE = "Candidate Lifecycle"
EVIDENCE_CANDIDATE_TYPE = "web_evidence_candidate"
EVIDENCE_CANDIDATE_OBJECT_TYPE = "Evidence Candidate"
SOURCE_STORE = "source"
SOURCE_OBJECT_TYPE = "Source"
WEB_SOURCE_ORIGIN = "web_source_candidate"
QUALIFIED_STATUS = "qualified_for_evidence_candidate_extraction"
WEB_CACHE_OBJECT_TYPE = "Web Cache Artifact"
CACHE_DIR = "sources/web_cache"
REPORT_JSON = "web_evidence_candidate_report.json"
REPORT_MD = "web_evidence_candidate_report.md"
TRUTH_KEY = "source" + "_of" + "_truth"
BOUNDARY_TERMS = (
    "selected" + "_process",
    "recommended" + "_process",
    "manufacturing" + "_feasibility",
    "process" + "_selection",
    "process" + "_recommendation",
    "reliability" + "_score",
    "Process" + "Claim",
    "Process" + "Evidence",
    "Manufacturing" + "Process" + "Entity",
    "Process" + " Inference" + " Agent",
)
DISALLOWED_PACKET_OBJECT_TYPES = {"Evidence", "Claim", "BOM Item"}
REQUIRED_PACKET_FIELDS = (
    "object_type",
    "object_id",
    "candidate_type",
    "status",
    "lifecycle_target",
    "current_state",
    "previous_state",
    "resulting_state",
    "transition_reason",
    "source_id",
    "cache_artifact_id",
    "provider",
    "candidates",
)
REQUIRED_CANDIDATE_FIELDS = (
    "candidate_object_type",
    "candidate_id",
    "source_id",
    "cache_artifact_id",
    "source_url",
    "content_path",
    "content_sha256",
    "source_location",
    "excerpt_text",
    "modality",
    "directness",
    "quality",
    "applicability_context",
    "candidate_status",
    "evidence_required_validation",
    "review_required",
    "conversion_required",
    "notes",
)


class WebEvidenceCandidateExtractorError(ValueError):
    """Raised when web Evidence candidate extraction violates Step 32 boundaries."""


def load_qualified_web_source(root: Path | str, source_id: str) -> dict[str, Any]:
    """Read a qualified cached web Source eligible for candidate extraction."""
    _validate_object_id(source_id, "source_id")
    try:
        source = read_object(root, SOURCE_STORE, source_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise WebEvidenceCandidateExtractorError("qualified web Source does not exist") from error
    if source.get("object_type") != SOURCE_OBJECT_TYPE:
        raise WebEvidenceCandidateExtractorError("web Source must use Source object type")
    if not _source_is_candidate_extractable(root, source_id, source):
        raise WebEvidenceCandidateExtractorError("web Source is not eligible for Evidence candidate extraction")
    return source


def load_latest_web_cache_artifact(root: Path | str, source_id: str) -> dict[str, Any]:
    """Load metadata for the latest cache artifact linked by a qualified web Source."""
    source = load_qualified_web_source(root, source_id)
    artifact_id = str(source.get("latest_cache_artifact", ""))
    if not _safe_object_id(artifact_id):
        raise WebEvidenceCandidateExtractorError("latest cache artifact is missing")
    metadata_path = _cache_metadata_path(Path(root), artifact_id)
    if not metadata_path.is_file():
        raise WebEvidenceCandidateExtractorError("latest cache artifact metadata is missing")
    try:
        artifact = json.loads(metadata_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise WebEvidenceCandidateExtractorError("latest cache artifact metadata is invalid JSON") from error
    if not isinstance(artifact, Mapping):
        raise WebEvidenceCandidateExtractorError("latest cache artifact metadata must be an object")
    if artifact.get("source_id") != source_id:
        raise WebEvidenceCandidateExtractorError("latest cache artifact does not match Source")
    if not _validate_cache_artifact_for_candidates(root, artifact)["passed"]:
        raise WebEvidenceCandidateExtractorError("latest cache artifact is not valid for candidate extraction")
    return dict(artifact)


def extract_candidate_excerpts_from_cached_content(
    root: Path | str,
    source_id: str,
    extraction_hints: Mapping[str, Sequence[str]] | Sequence[str] | None = None,
) -> list[dict[str, Any]]:
    """Select verbatim cached-content lines matching local extraction hints."""
    source = load_qualified_web_source(root, source_id)
    artifact = load_latest_web_cache_artifact(root, source_id)
    root_path = Path(root)
    content_path = root_path / str(artifact["content_path"])
    if not content_path.is_file():
        raise WebEvidenceCandidateExtractorError("cached content file is missing")
    text = content_path.read_text(encoding="utf-8")
    terms = _normalize_terms(extraction_hints)
    lines = text.splitlines()
    selected: list[tuple[int, str]] = []
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        if not terms or any(term.lower() in line.lower() for term in terms):
            selected.append((line_number, line))
    if not selected and terms:
        raise WebEvidenceCandidateExtractorError("no cached content lines matched extraction hints")

    excerpts = []
    for line_number, line in selected:
        excerpts.append(
            {
                "source_id": source_id,
                "cache_artifact_id": str(artifact["artifact_id"]),
                "source_url": str(source.get("source_url", "")),
                "content_path": str(artifact["content_path"]),
                "content_sha256": str(artifact["content_sha256"]),
                "line_start": line_number,
                "line_end": line_number,
                "excerpt_text": line,
            }
        )
    return excerpts


def build_web_evidence_candidate_packet(
    root: Path | str,
    source_id: str,
    excerpts: Sequence[Mapping[str, Any]],
    packet_id: str | None = None,
) -> dict[str, Any]:
    """Build a Candidate Lifecycle packet from deterministic cached-content excerpts."""
    source = load_qualified_web_source(root, source_id)
    artifact = load_latest_web_cache_artifact(root, source_id)
    resolved_packet_id = packet_id or f"web_evidence_candidate_packet_{source_id}_000001"
    _validate_object_id(resolved_packet_id, "packet_id")
    if not excerpts:
        raise WebEvidenceCandidateExtractorError("at least one candidate excerpt is required")
    candidates = []
    for index, excerpt in enumerate(excerpts, start=1):
        excerpt_text = str(excerpt.get("excerpt_text", ""))
        candidates.append(
            {
                "candidate_object_type": EVIDENCE_CANDIDATE_OBJECT_TYPE,
                "candidate_id": f"{resolved_packet_id}_candidate_{index:03d}",
                "source_id": source_id,
                "cache_artifact_id": str(artifact["artifact_id"]),
                "source_url": str(source.get("source_url", "")),
                "content_path": str(artifact["content_path"]),
                "content_sha256": str(artifact["content_sha256"]),
                "source_location": {
                    "line_start": int(excerpt.get("line_start", 0)),
                    "line_end": int(excerpt.get("line_end", 0)),
                    "content_path": str(artifact["content_path"]),
                    "content_sha256": str(artifact["content_sha256"]),
                },
                "excerpt_text": excerpt_text,
                "modality": "text",
                "directness": "source_excerpt",
                "quality": "candidate_unreviewed",
                "applicability_context": "unknown",
                "candidate_status": "candidate",
                "evidence_required_validation": True,
                "review_required": True,
                "conversion_required": True,
                "notes": "Verbatim cached Source excerpt selected by deterministic local matching. Candidate is not Evidence.",
            }
        )
    return {
        "object_type": LIFECYCLE_OBJECT_TYPE,
        "object_id": resolved_packet_id,
        "candidate_type": EVIDENCE_CANDIDATE_TYPE,
        "status": "candidate_extracted",
        "lifecycle_target": "evidence_candidate",
        "current_state": "candidate_extracted",
        "previous_state": "qualified_cached_source",
        "resulting_state": "candidate_extracted",
        "transition_reason": "Qualified cached web Source produced verbatim Evidence Candidate excerpts for later validation and conversion.",
        "source_id": source_id,
        "cache_artifact_id": str(artifact["artifact_id"]),
        "provider": "deterministic_local_extractor",
        "candidates": candidates,
    }


def validate_web_evidence_candidate_packet(root: Path | str, packet: Mapping[str, Any]) -> dict[str, Any]:
    """Return structured validation results for a web Evidence Candidate packet."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(packet, Mapping):
        return _validation_report([_violation("packet", "candidate packet must be an object")], warnings)
    for field in REQUIRED_PACKET_FIELDS:
        if field not in packet:
            violations.append(_violation(field, "required packet field is missing"))
    object_type = packet.get("object_type")
    if object_type in DISALLOWED_PACKET_OBJECT_TYPES:
        violations.append(_violation("object_type", "candidate packet must not be a knowledge object"))
    elif object_type != LIFECYCLE_OBJECT_TYPE:
        violations.append(_violation("object_type", "candidate packet must use Candidate Lifecycle object type"))
    if not _safe_object_id(packet.get("object_id")):
        violations.append(_violation("object_id", "packet id must be a safe local object id"))
    if packet.get("candidate_type") != EVIDENCE_CANDIDATE_TYPE:
        violations.append(_violation("candidate_type", "candidate type must be web_evidence_candidate"))
    if packet.get("status") != "candidate_extracted":
        violations.append(_violation("status", "packet status must be candidate_extracted"))
    if packet.get("provider") != "deterministic_local_extractor":
        violations.append(_violation("provider", "packet must use deterministic local extractor provider"))
    for field in ("source_id", "cache_artifact_id", "lifecycle_target", "current_state", "previous_state", "resulting_state", "transition_reason"):
        if not _has_text(packet.get(field)):
            violations.append(_violation(field, "required packet field is blank"))
    if _contains_boundary_term(packet):
        violations.append(_violation("policy_boundary", "candidate packet contains a disallowed boundary marker"))
    if _claims_truth_authority(packet):
        violations.append(_violation("truth_authority", "candidate packet must not claim truth authority"))
    if _claims_evidence(packet):
        violations.append(_violation("evidence_boundary", "candidate packet must not claim Evidence status"))
    if _claims_claim_support(packet):
        violations.append(_violation("claim_boundary", "candidate packet must not claim to support a Claim directly"))
    if _claims_direct_bom(packet):
        violations.append(_violation("bom_boundary", "candidate packet must not claim BOM creation"))

    candidates = packet.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        violations.append(_violation("candidates", "packet must contain at least one candidate"))
        candidates = []
    artifact_cache: dict[str, dict[str, Any]] = {}
    content_cache: dict[str, str] = {}
    for index, candidate in enumerate(candidates):
        _validate_candidate(root, packet, candidate, index, artifact_cache, content_cache, violations, warnings)
    return _validation_report(violations, warnings)


def write_web_evidence_candidate_packet(root: Path | str, packet: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and write a web Evidence Candidate packet under stores/lifecycle."""
    root_path = Path(root)
    validation = validate_web_evidence_candidate_packet(root_path, packet)
    if not validation["passed"]:
        raise WebEvidenceCandidateExtractorError("web Evidence Candidate packet validation failed")
    packet_data = dict(packet)
    packet_id = str(packet_data["object_id"])
    packet_path = root_path / "stores" / LIFECYCLE_STORE / f"{packet_id}.json"
    if packet_path.exists():
        raise WebEvidenceCandidateExtractorError("web Evidence Candidate packet already exists")
    audit_id, ordering = _next_audit_id(root_path, f"{packet_id}_created")
    packet_data["audit_event"] = audit_id
    try:
        created = create_object(root_path, LIFECYCLE_STORE, packet_id, packet_data)
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": packet_id,
                "audited_object_type": LIFECYCLE_OBJECT_TYPE,
                "event": "web_evidence_candidate_packet_created",
                "prior_state": {"object_id": packet_id, "status": "not_created"},
                "resulting_state": created,
                "trigger": "web_evidence_candidate_extractor",
                "reason": "Verbatim cached web Source excerpts were recorded as candidate-only Evidence Candidate data.",
                "ordering_information": ordering,
                "component": "web_evidence_candidate_extractor",
            },
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise WebEvidenceCandidateExtractorError(str(error)) from error
    return created


def list_web_evidence_candidate_packets(root: Path | str) -> list[dict[str, Any]]:
    """List web Evidence Candidate packet summaries from the lifecycle store."""
    packets = []
    try:
        object_ids = list_objects(root, LIFECYCLE_STORE)
    except ObjectStoreError as error:
        raise WebEvidenceCandidateExtractorError(str(error)) from error
    for object_id in object_ids:
        try:
            packet = read_object(root, LIFECYCLE_STORE, object_id)
        except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
            continue
        if packet.get("candidate_type") == EVIDENCE_CANDIDATE_TYPE:
            packets.append(
                {
                    "object_id": object_id,
                    "source_id": packet.get("source_id", ""),
                    "cache_artifact_id": packet.get("cache_artifact_id", ""),
                    "status": packet.get("status", ""),
                    "candidate_count": len(packet.get("candidates") or []),
                }
            )
    return sorted(packets, key=lambda item: item["object_id"])


def run_web_evidence_candidate_check(root: Path | str) -> dict[str, Any]:
    """Validate all web Evidence Candidate packets and write a report."""
    root_path = Path(root)
    packets = []
    violations = []
    warnings = []
    candidate_count = 0
    valid_candidate_count = 0
    try:
        object_ids = list_objects(root_path, LIFECYCLE_STORE)
    except ObjectStoreError as error:
        raise WebEvidenceCandidateExtractorError(str(error)) from error
    for object_id in object_ids:
        try:
            packet = read_object(root_path, LIFECYCLE_STORE, object_id)
        except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
            continue
        if packet.get("candidate_type") != EVIDENCE_CANDIDATE_TYPE:
            continue
        result = validate_web_evidence_candidate_packet(root_path, packet)
        packet_candidates = len(packet.get("candidates") or [])
        candidate_count += packet_candidates
        if result["passed"]:
            valid_candidate_count += packet_candidates
        else:
            violations.extend(dict(item, packet_id=object_id) for item in result["violations"])
        warnings.extend(dict(item, packet_id=object_id) for item in result["warnings"])
        packets.append(
            {
                "object_id": object_id,
                "source_id": packet.get("source_id", ""),
                "cache_artifact_id": packet.get("cache_artifact_id", ""),
                "status": packet.get("status", ""),
                "candidate_count": packet_candidates,
                "passed": result["passed"],
            }
        )
    passed = not violations
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "packet_count": len(packets),
        "candidate_count": candidate_count,
        "valid_candidate_count": valid_candidate_count,
        "invalid_candidate_count": candidate_count - valid_candidate_count,
        "packets": packets,
        "violations": violations,
        "warnings": warnings,
        "blocking_issues": [
            {
                "rule": item.get("field", "web_evidence_candidate"),
                "message": item.get("message", "web Evidence Candidate validation failed"),
                "packet_id": item.get("packet_id", ""),
                "blocking": True,
            }
            for item in violations
        ],
        "limitations": [
            "Evidence Candidate packets are not Evidence objects.",
            "Cached web content remains Source content until later validation, review, and conversion.",
            "Step 32 does not create Claims, BOM Items, extracted artifacts, or downstream truth state.",
        ],
        "next_recommended_step": "Codex Step 33 - Web Claim Candidate Generation",
    }
    return write_web_evidence_candidate_report(root_path, report)


def write_web_evidence_candidate_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write web Evidence Candidate reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(
        json.dumps(report_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path, "web_evidence_candidate_report_check")
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "web_evidence_candidate_report",
                "audited_object_type": "Web Evidence Candidate Report",
                "event": "web_evidence_candidate_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "packet_count": report_data["packet_count"],
                    "candidate_count": report_data["candidate_count"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_evidence_candidate_extractor",
                "reason": "Web Evidence Candidate packets were validated without creating Evidence or downstream objects.",
                "ordering_information": ordering,
                "component": "web_evidence_candidate_extractor",
            },
        )
    except AuditRecorderError as error:
        raise WebEvidenceCandidateExtractorError(str(error)) from error
    return report_data


def _source_is_candidate_extractable(root: Path | str, source_id: str, source: Mapping[str, Any]) -> bool:
    return (
        source.get("object_type") == SOURCE_OBJECT_TYPE
        and source.get("source_type") == "webpage"
        and source.get("source_origin") == WEB_SOURCE_ORIGIN
        and source.get("source_url")
        and source.get("candidate_packet_id")
        and source.get("cache_status") == "cached"
        and source.get("provenance_status") == "captured"
        and source.get("qualification_status") == QUALIFIED_STATUS
        and source.get("evidence_candidate_eligible") is True
        and source.get("latest_cache_artifact")
        and can_web_source_produce_evidence_candidates(root, source_id)
        and source.get(TRUTH_KEY) is not True
        and not _contains_boundary_term(source)
    )


def _validate_candidate(
    root: Path | str,
    packet: Mapping[str, Any],
    candidate: Any,
    index: int,
    artifact_cache: dict[str, dict[str, Any]],
    content_cache: dict[str, str],
    violations: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
) -> None:
    prefix = f"candidates[{index}]"
    if not isinstance(candidate, Mapping):
        violations.append(_violation(prefix, "candidate must be an object"))
        return
    for field in REQUIRED_CANDIDATE_FIELDS:
        if field not in candidate:
            violations.append(_violation(f"{prefix}.{field}", "required candidate field is missing"))
    if candidate.get("object_type") == "Evidence" or candidate.get("candidate_object_type") == "Evidence":
        violations.append(_violation(f"{prefix}.candidate_object_type", "candidate must remain an Evidence Candidate"))
    elif candidate.get("candidate_object_type") != EVIDENCE_CANDIDATE_OBJECT_TYPE:
        violations.append(_violation(f"{prefix}.candidate_object_type", "candidate object type must be Evidence Candidate"))
    if candidate.get("candidate_status") != "candidate":
        violations.append(_violation(f"{prefix}.candidate_status", "candidate status must remain candidate"))
    for field in ("candidate_id", "source_id", "cache_artifact_id", "source_url", "content_path", "content_sha256", "excerpt_text"):
        if not _has_text(candidate.get(field)):
            violations.append(_violation(f"{prefix}.{field}", "required candidate field is blank"))
    if not isinstance(candidate.get("source_location"), Mapping):
        violations.append(_violation(f"{prefix}.source_location", "source location must be an object"))
    else:
        location = candidate["source_location"]
        for field in ("line_start", "line_end", "content_path", "content_sha256"):
            if field not in location:
                violations.append(_violation(f"{prefix}.source_location.{field}", "source location field is missing"))
        if not isinstance(location.get("line_start"), int) or not isinstance(location.get("line_end"), int):
            violations.append(_violation(f"{prefix}.source_location.lines", "source location must use numeric line positions"))
    for field in ("evidence_required_validation", "review_required", "conversion_required"):
        if candidate.get(field) is not True:
            violations.append(_violation(f"{prefix}.{field}", "candidate boundary flag must be true"))
    if candidate.get("modality") != "text":
        violations.append(_violation(f"{prefix}.modality", "web Evidence Candidate modality must be text"))
    if _contains_boundary_term(candidate):
        violations.append(_violation(f"{prefix}.policy_boundary", "candidate contains a disallowed boundary marker"))
    if _claims_truth_authority(candidate):
        violations.append(_violation(f"{prefix}.truth_authority", "candidate must not claim truth authority"))
    if _claims_evidence(candidate):
        violations.append(_violation(f"{prefix}.evidence_boundary", "candidate must not claim Evidence status"))
    if _claims_claim_support(candidate):
        violations.append(_violation(f"{prefix}.claim_boundary", "candidate must not claim to support a Claim directly"))
    if _claims_direct_bom(candidate):
        violations.append(_violation(f"{prefix}.bom_boundary", "candidate must not claim BOM creation"))

    source_id = str(candidate.get("source_id", ""))
    artifact_id = str(candidate.get("cache_artifact_id", ""))
    if packet.get("source_id") and source_id != packet.get("source_id"):
        violations.append(_violation(f"{prefix}.source_id", "candidate source_id must match packet source_id"))
    if packet.get("cache_artifact_id") and artifact_id != packet.get("cache_artifact_id"):
        violations.append(_violation(f"{prefix}.cache_artifact_id", "candidate cache artifact must match packet cache artifact"))
    if _safe_object_id(artifact_id):
        artifact = artifact_cache.get(artifact_id)
        if artifact is None:
            try:
                artifact = _read_cache_artifact(root, artifact_id)
            except WebEvidenceCandidateExtractorError as error:
                violations.append(_violation(f"{prefix}.cache_artifact_id", str(error)))
                artifact = {}
            artifact_cache[artifact_id] = artifact
        if artifact:
            artifact_validation = _validate_cache_artifact_for_candidates(root, artifact)
            if not artifact_validation["passed"]:
                violations.extend(
                    _violation(f"{prefix}.cache_artifact.{item['field']}", item["message"])
                    for item in artifact_validation["violations"]
                )
            if source_id and artifact.get("source_id") != source_id:
                violations.append(_violation(f"{prefix}.source_id", "candidate source does not match cache artifact"))
            if candidate.get("source_url") != artifact.get("source_url"):
                violations.append(_violation(f"{prefix}.source_url", "candidate source_url must match cache artifact"))
            if candidate.get("content_path") != artifact.get("content_path"):
                violations.append(_violation(f"{prefix}.content_path", "candidate content_path must match cache artifact"))
            if candidate.get("content_sha256") != artifact.get("content_sha256"):
                violations.append(_violation(f"{prefix}.content_sha256", "candidate content hash must match cache artifact"))
            content_key = str(artifact.get("content_path", ""))
            content = content_cache.get(content_key)
            if content is None and content_key:
                content_file = Path(root) / content_key
                if content_file.is_file():
                    content = content_file.read_text(encoding="utf-8")
                else:
                    content = ""
                content_cache[content_key] = content
            if candidate.get("excerpt_text") and candidate.get("excerpt_text") not in (content or ""):
                violations.append(_violation(f"{prefix}.excerpt_text", "candidate excerpt must be verbatim cached content"))
    else:
        violations.append(_violation(f"{prefix}.cache_artifact_id", "cache artifact id must be safe"))


def _validate_cache_artifact_for_candidates(root: Path | str, artifact: Mapping[str, Any]) -> dict[str, Any]:
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if artifact.get("object_type") != WEB_CACHE_OBJECT_TYPE:
        violations.append(_violation("object_type", "cache artifact must use Web Cache Artifact object type"))
    for field in ("artifact_id", "source_id", "source_url", "content_path", "content_sha256"):
        if not _has_text(artifact.get(field)):
            violations.append(_violation(field, "cache artifact required field is blank"))
    if artifact.get("cache_status") != "cached":
        violations.append(_violation("cache_status", "cache artifact must be cached"))
    if artifact.get("provenance_status") != "captured":
        violations.append(_violation("provenance_status", "cache artifact provenance must be captured"))
    if artifact.get("evidence_status") != "not_evidence":
        violations.append(_violation("evidence_status", "cache artifact must not be Evidence"))
    if artifact.get("extraction_status") != "not_extracted":
        violations.append(_violation("extraction_status", "cache artifact must not be an extracted artifact"))
    if artifact.get(TRUTH_KEY) is True:
        violations.append(_violation(TRUTH_KEY, "cache artifact must not claim truth authority"))
    if _contains_boundary_term(artifact):
        violations.append(_violation("policy_boundary", "cache artifact contains a disallowed boundary marker"))
    if _claims_evidence(artifact):
        violations.append(_violation("evidence_boundary", "cache artifact must not claim Evidence status"))
    if _claims_claim_support(artifact):
        violations.append(_violation("claim_boundary", "cache artifact must not claim to support a Claim"))
    if _claims_direct_bom(artifact):
        violations.append(_violation("bom_boundary", "cache artifact must not claim BOM creation"))
    content_path = Path(root) / str(artifact.get("content_path", ""))
    if _has_text(artifact.get("content_path")) and content_path.is_file() and _has_text(artifact.get("content_sha256")):
        actual_hash = hashlib.sha256(content_path.read_bytes()).hexdigest()
        if actual_hash != artifact["content_sha256"]:
            violations.append(_violation("content_sha256", "cache content hash does not match content file"))
    else:
        violations.append(_violation("content_path", "cache content file must exist"))
    return _validation_report(violations, warnings)


def _read_cache_artifact(root: Path | str, artifact_id: str) -> dict[str, Any]:
    metadata_path = _cache_metadata_path(Path(root), artifact_id)
    if not metadata_path.is_file():
        raise WebEvidenceCandidateExtractorError("cache artifact metadata is missing")
    try:
        data = json.loads(metadata_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise WebEvidenceCandidateExtractorError("cache artifact metadata is invalid JSON") from error
    if not isinstance(data, Mapping):
        raise WebEvidenceCandidateExtractorError("cache artifact metadata must be an object")
    return dict(data)


def _cache_metadata_path(root: Path, artifact_id: str) -> Path:
    _validate_object_id(artifact_id, "artifact_id")
    return root / CACHE_DIR / f"{artifact_id}.json"


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Evidence Candidate Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: stores/lifecycle",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- packet_count: {report['packet_count']}",
        f"- candidate_count: {report['candidate_count']}",
        f"- valid_candidate_count: {report['valid_candidate_count']}",
        f"- invalid_candidate_count: {report['invalid_candidate_count']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Candidate Packets",
    ]
    if report["packets"]:
        for packet in report["packets"]:
            lines.append(
                f"- {packet['object_id']}: source={packet['source_id']}, "
                f"cache={packet['cache_artifact_id']}, candidates={packet['candidate_count']}, "
                f"passed={str(packet['passed']).lower()}"
            )
    else:
        lines.append("- No web Evidence Candidate packets are currently recorded.")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']} ({issue.get('packet_id', '')})" for issue in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def _validation_report(violations: list[dict[str, Any]], warnings: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "passed": not violations,
        "violations": violations,
        "warnings": warnings,
    }


def _violation(field: str, message: str) -> dict[str, Any]:
    return {
        "field": field,
        "message": message,
        "blocking": True,
    }


def _normalize_terms(extraction_hints: Mapping[str, Sequence[str]] | Sequence[str] | None) -> list[str]:
    if extraction_hints is None:
        return []
    values: list[Any] = []
    if isinstance(extraction_hints, Mapping):
        for key in ("item_keywords", "material_keywords", "target_terms"):
            current = extraction_hints.get(key)
            if isinstance(current, str):
                values.append(current)
            elif isinstance(current, Sequence):
                values.extend(current)
    elif isinstance(extraction_hints, str):
        values.append(extraction_hints)
    elif isinstance(extraction_hints, Sequence):
        values.extend(extraction_hints)
    return sorted({str(item).strip() for item in values if str(item).strip()})


def _claims_truth_authority(value: Any) -> bool:
    if isinstance(value, Mapping):
        if value.get(TRUTH_KEY) is True:
            return True
        return any(_claims_truth_authority(item) for item in value.values())
    if isinstance(value, list):
        return any(_claims_truth_authority(item) for item in value)
    text = str(value).lower()
    return "source of truth" in text or "source_of_truth" in text


def _claims_evidence(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(
        phrase in text
        for phrase in (
            "candidate is evidence",
            "web candidate is evidence",
            "excerpt is evidence",
            "confirmed evidence",
            "evidence object",
            '"object_type": "evidence"',
        )
    )


def _claims_claim_support(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(
        phrase in text
        for phrase in (
            "supports claim",
            "support claim",
            "support a claim",
            "supporting claim",
            "claim support",
        )
    )


def _claims_direct_bom(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(
        phrase in text
        for phrase in (
            "create bom",
            "bom creation",
            "bom item",
            "direct bom",
            "web-to-bom",
            "web to bom",
        )
    )


def _contains_boundary_term(value: Any) -> bool:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if any(term in str(key) for term in BOUNDARY_TERMS):
                return True
            if _contains_boundary_term(item):
                return True
    elif isinstance(value, list):
        return any(_contains_boundary_term(item) for item in value)
    elif isinstance(value, str):
        return any(term in value for term in BOUNDARY_TERMS)
    return False


def _next_audit_id(root: Path, suffix: str) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_suffix = _safe_filename_part(suffix)
    while True:
        audit_id = f"audit_web_evidence_candidate_{safe_suffix}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _validate_object_id(value: Any, field_name: str) -> None:
    if not _safe_object_id(value):
        raise WebEvidenceCandidateExtractorError(f"{field_name} must be a safe local object id")


def _safe_object_id(value: Any) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and value not in {".", ".."}
        and "/" not in value
        and "\\" not in value
        and not value.startswith(".")
    )


def _safe_filename_part(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
    return cleaned.strip("_") or "web_evidence_candidate"


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract candidate-only Evidence excerpts from qualified cached web Sources.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    extract_parser = subparsers.add_parser("extract-candidates")
    extract_parser.add_argument("--root", default=".")
    extract_parser.add_argument("--source-id", required=True)
    extract_parser.add_argument("--packet-id")
    extract_parser.add_argument("--target-term", action="append", default=[])

    list_parser = subparsers.add_parser("list-candidates")
    list_parser.add_argument("--root", default=".")

    validate_parser = subparsers.add_parser("validate-candidates")
    validate_parser.add_argument("--root", default=".")

    check_parser = subparsers.add_parser("evidence-candidate-check")
    check_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    if args.command == "extract-candidates":
        excerpts = extract_candidate_excerpts_from_cached_content(
            args.root,
            args.source_id,
            {"target_terms": args.target_term},
        )
        packet = build_web_evidence_candidate_packet(args.root, args.source_id, excerpts, packet_id=args.packet_id)
        print(json.dumps(write_web_evidence_candidate_packet(args.root, packet), indent=2, sort_keys=True))
        return 0
    if args.command == "list-candidates":
        print(json.dumps(list_web_evidence_candidate_packets(args.root), indent=2, sort_keys=True))
        return 0
    if args.command == "validate-candidates":
        root = Path(args.root)
        validations = []
        for item in list_web_evidence_candidate_packets(root):
            packet = read_object(root, LIFECYCLE_STORE, item["object_id"])
            validations.append({"object_id": item["object_id"], **validate_web_evidence_candidate_packet(root, packet)})
        print(json.dumps({"passed": all(item["passed"] for item in validations), "packets": validations}, indent=2, sort_keys=True))
        return 0
    if args.command == "evidence-candidate-check":
        print(json.dumps(run_web_evidence_candidate_check(args.root), indent=2, sort_keys=True))
        return 0
    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
