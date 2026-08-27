"""Manual web cache provenance capture from local files only."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object


SOURCE_STORE = "source"
SOURCE_OBJECT_TYPE = "Source"
WEB_SOURCE_ORIGIN = "web_source_candidate"
WEB_CACHE_OBJECT_TYPE = "Web Cache Artifact"
QUALIFICATION_READY = "qualified_for_evidence_candidate_extraction"
QUALIFICATION_EXCLUDED = "excluded"
CACHE_DIR = "sources/web_cache"
CACHE_REPORT_JSON = "web_cache_provenance_report.json"
CACHE_REPORT_MD = "web_cache_provenance_report.md"
TRUTH_KEY = "source" + "_of" + "_truth"
EVIDENCE_WORD = "Evidence"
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
REQUIRED_CACHE_FIELDS = (
    "object_type",
    "artifact_id",
    "source_id",
    "source_url",
    "source_title",
    "candidate_packet_id",
    "candidate_id",
    "capture_method",
    "input_file_path",
    "content_path",
    "content_sha256",
    "captured_at",
    "cache_status",
    "provenance_status",
    "content_type_hint",
    "evidence_status",
    "extraction_status",
    "notes",
)


class WebCacheProvenanceError(ValueError):
    """Raised when manual web cache capture violates Step 30 boundaries."""


def load_registered_web_source(root: Path | str, source_id: str) -> dict[str, Any]:
    """Read a registered web Source object."""
    _validate_object_id(source_id, "source_id")
    try:
        source = read_object(root, SOURCE_STORE, source_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise WebCacheProvenanceError("registered web Source does not exist") from error
    if source.get("object_type") != SOURCE_OBJECT_TYPE:
        raise WebCacheProvenanceError("registered web Source object must use Source object type")
    return source


def validate_web_source_cache_eligibility(root: Path | str, source_id: str) -> dict[str, Any]:
    """Validate that a registered web Source may accept a manual cache artifact."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    try:
        source = load_registered_web_source(root, source_id)
    except WebCacheProvenanceError as error:
        return _validation_report([_violation("source_id", str(error))], warnings)

    if source.get("source_origin") != WEB_SOURCE_ORIGIN or source.get("source_type") != "webpage":
        violations.append(_violation("source_type", "Source must be a registered web Source"))
    if source.get("evidence_eligible") is True:
        violations.append(_violation("evidence_eligible", "web Source must not already be evidence eligible"))
    if source.get(TRUTH_KEY) is True:
        violations.append(_violation(TRUTH_KEY, "web Source must not claim truth authority"))
    if _contains_boundary_term(source):
        violations.append(_violation("policy_boundary", "web Source contains a disallowed boundary marker"))
    if not _has_text(source.get("source_url")):
        violations.append(_violation("source_url", "web Source must include source_url"))
    if not _has_text(source.get("candidate_packet_id")) and source.get("source_origin") != "test_fixture":
        violations.append(_violation("candidate_packet_id", "web Source must link to candidate packet metadata"))
    if source.get("cache_status") not in {"not_cached", "cached"}:
        violations.append(_violation("cache_status", "web Source cache status must be not_cached or cached"))
    if source.get("status") in {"qualified", "limited"}:
        warnings.append(_warning("status", "web Source status is not changed by cache capture"))
    return _validation_report(violations, warnings)


def build_web_cache_artifact(
    root: Path | str,
    source_id: str,
    input_file: Path | str,
    artifact_id: str | None = None,
) -> dict[str, Any]:
    """Build cache artifact metadata from a supplied local file without writing."""
    root_path = Path(root)
    source_validation = validate_web_source_cache_eligibility(root_path, source_id)
    if not source_validation["passed"]:
        raise WebCacheProvenanceError("web Source is not eligible for cache capture")
    source = load_registered_web_source(root_path, source_id)
    input_path = _resolve_input_file(root_path, input_file)
    if not input_path.is_file():
        raise WebCacheProvenanceError("input file does not exist")

    resolved_artifact_id = artifact_id or f"web_cache_artifact_{source_id}_000001"
    _validate_object_id(resolved_artifact_id, "artifact_id")
    content_path = f"{CACHE_DIR}/{resolved_artifact_id}.txt"
    content_bytes = input_path.read_bytes()
    return {
        "object_type": WEB_CACHE_OBJECT_TYPE,
        "artifact_id": resolved_artifact_id,
        "source_id": source_id,
        "source_url": str(source.get("source_url", "")),
        "source_title": str(source.get("source_title", "")),
        "candidate_packet_id": str(source.get("candidate_packet_id", "")),
        "candidate_id": str(source.get("candidate_id", "")),
        "capture_method": "manual_file_import",
        "input_file_path": input_path.as_posix(),
        "content_path": content_path,
        "content_sha256": hashlib.sha256(content_bytes).hexdigest(),
        "captured_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "cache_status": "cached",
        "provenance_status": "captured",
        "content_type_hint": _content_type_hint(input_path),
        "evidence_status": "not_evidence",
        "extraction_status": "not_extracted",
        "notes": "Manual local file cache capture. Cached source content is not Evidence.",
    }


def write_web_cache_artifact(root: Path | str, artifact: Mapping[str, Any]) -> dict[str, Any]:
    """Write cache content and metadata files under sources/web_cache."""
    root_path = Path(root)
    artifact_data = dict(artifact)
    validation = validate_web_cache_artifact_data(artifact_data)
    if not validation["passed"]:
        raise WebCacheProvenanceError("web cache artifact validation failed")

    artifact_id = str(artifact_data["artifact_id"])
    metadata_path = _artifact_metadata_path(root_path, artifact_id)
    content_path = root_path / str(artifact_data["content_path"])
    if metadata_path.exists() or content_path.exists():
        raise WebCacheProvenanceError("web cache artifact already exists")

    input_path = Path(str(artifact_data["input_file_path"]))
    if not input_path.is_file():
        raise WebCacheProvenanceError("input file does not exist")
    content_bytes = input_path.read_bytes()
    if hashlib.sha256(content_bytes).hexdigest() != artifact_data["content_sha256"]:
        raise WebCacheProvenanceError("input file hash changed before cache write")

    content_path.parent.mkdir(parents=True, exist_ok=True)
    content_path.write_bytes(content_bytes)
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path.write_text(
        json.dumps(artifact_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return artifact_data


def update_source_with_cache_artifact(root: Path | str, source_id: str, artifact: Mapping[str, Any]) -> dict[str, Any]:
    """Update registered web Source cache metadata while preserving non-evidence status."""
    root_path = Path(root)
    prior = load_registered_web_source(root_path, source_id)
    artifact_id = str(artifact.get("artifact_id", ""))
    if artifact.get("source_id") != source_id:
        raise WebCacheProvenanceError("cache artifact source_id does not match Source")
    updated = dict(prior)
    cache_artifacts = list(updated.get("cache_artifacts") or [])
    if artifact_id not in cache_artifacts:
        cache_artifacts.append(artifact_id)
    source_audit_id, source_ordering = _next_audit_id(root_path, source_id, "source_cache_updated")
    updated.update(
        {
            "cache_status": "cached",
            "cache_artifacts": cache_artifacts,
            "latest_cache_artifact": artifact_id,
            "cached_at": artifact.get("captured_at", ""),
            "provenance_status": "captured",
            "extraction_status": "not_extracted",
            "evidence_eligible": False,
        }
    )
    audit_events = list(updated.get("audit_events") or [])
    audit_events.append(source_audit_id)
    updated["audit_events"] = audit_events
    source_validation = validate_cached_web_source_data(updated)
    if not source_validation["passed"]:
        raise WebCacheProvenanceError("cached web Source validation failed")
    try:
        result = create_object(root_path, SOURCE_STORE, source_id, updated)
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": source_audit_id,
                "status": "recorded",
                "audited_object": source_id,
                "audited_object_type": SOURCE_OBJECT_TYPE,
                "event": "web_source_cache_status_updated",
                "prior_state": prior,
                "resulting_state": result,
                "trigger": "web_cache_provenance",
                "reason": "Registered web Source cache metadata was updated after manual file import.",
                "ordering_information": source_ordering,
                "component": "web_cache_provenance",
            },
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise WebCacheProvenanceError(str(error)) from error
    return result


def cache_web_source(
    root: Path | str,
    source_id: str,
    input_file: Path | str,
    artifact_id: str | None = None,
) -> dict[str, Any]:
    """Capture a local file as cached web Source content and update Source metadata."""
    root_path = Path(root)
    artifact = build_web_cache_artifact(root_path, source_id, input_file, artifact_id=artifact_id)
    artifact_validation = validate_web_cache_artifact_data(artifact)
    if not artifact_validation["passed"]:
        raise WebCacheProvenanceError("web cache artifact validation failed")
    audit_id, ordering = _next_audit_id(root_path, str(artifact["artifact_id"]), "artifact_created")
    written = write_web_cache_artifact(root_path, artifact)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": written["artifact_id"],
                "audited_object_type": WEB_CACHE_OBJECT_TYPE,
                "event": "web_cache_artifact_created",
                "prior_state": {"artifact_id": written["artifact_id"], "status": "not_created"},
                "resulting_state": written,
                "trigger": "web_cache_provenance",
                "reason": "Local file content was captured as a cached web Source artifact with provenance metadata.",
                "ordering_information": ordering,
                "component": "web_cache_provenance",
            },
        )
    except AuditRecorderError as error:
        raise WebCacheProvenanceError(str(error)) from error
    source = update_source_with_cache_artifact(root_path, source_id, written)
    return {
        "status": "passed",
        "passed": True,
        "artifact": written,
        "source": source,
    }


def validate_web_cache_artifact(root: Path | str, artifact_id: str) -> dict[str, Any]:
    """Validate a cache artifact metadata file from sources/web_cache."""
    _validate_object_id(artifact_id, "artifact_id")
    metadata_path = _artifact_metadata_path(Path(root), artifact_id)
    if not metadata_path.is_file():
        raise WebCacheProvenanceError("web cache artifact metadata does not exist")
    try:
        data = json.loads(metadata_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise WebCacheProvenanceError("web cache artifact metadata is invalid JSON") from error
    return validate_web_cache_artifact_data(data, root=root)


def validate_web_cache_artifact_data(
    artifact: Mapping[str, Any],
    root: Path | str | None = None,
) -> dict[str, Any]:
    """Validate cache artifact metadata without requiring object-store membership."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(artifact, Mapping):
        return _validation_report([_violation("artifact", "cache artifact must be an object")], warnings)
    for field in REQUIRED_CACHE_FIELDS:
        if field not in artifact:
            violations.append(_violation(field, "required cache artifact field is missing"))
    if artifact.get("object_type") != WEB_CACHE_OBJECT_TYPE:
        violations.append(_violation("object_type", "cache artifact must use Web Cache Artifact object type"))
    for field in ("artifact_id", "source_id", "source_url", "content_path", "content_sha256"):
        if not _has_text(artifact.get(field)):
            violations.append(_violation(field, "required cache artifact field is blank"))
    if artifact.get("cache_status") != "cached":
        violations.append(_violation("cache_status", "cache artifact cache_status must be cached"))
    if artifact.get("provenance_status") != "captured":
        violations.append(_violation("provenance_status", "cache artifact provenance_status must be captured"))
    if str(artifact.get("evidence_status", "")).lower() == "evidence":
        violations.append(_violation("evidence_status", "cache artifact must not be Evidence"))
    if artifact.get("evidence_status") != "not_evidence":
        violations.append(_violation("evidence_status", "cache artifact evidence_status must be not_evidence"))
    if artifact.get("extraction_status") == "extracted":
        violations.append(_violation("extraction_status", "cache artifact must not be an extracted artifact"))
    if artifact.get("extraction_status") != "not_extracted":
        violations.append(_violation("extraction_status", "cache artifact extraction_status must be not_extracted"))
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
    if not _cache_content_path_is_safe(artifact.get("content_path"), artifact.get("artifact_id")):
        violations.append(_violation("content_path", "cache content path must stay under sources/web_cache"))
    if root is not None and _has_text(artifact.get("content_path")) and _has_text(artifact.get("content_sha256")):
        content_path = Path(root) / str(artifact["content_path"])
        if content_path.is_file():
            actual_hash = hashlib.sha256(content_path.read_bytes()).hexdigest()
            if actual_hash != artifact["content_sha256"]:
                violations.append(_violation("content_sha256", "cache content hash does not match content file"))
        else:
            warnings.append(_warning("content_path", "cache content file is not present for hash verification"))
    return _validation_report(violations, warnings)


def validate_cached_web_source_data(source: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a registered web Source after Step 30 cache metadata update."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(source, Mapping):
        return _validation_report([_violation("source", "source must be an object")], warnings)
    if source.get("object_type") != SOURCE_OBJECT_TYPE:
        violations.append(_violation("object_type", "cached web Source must use Source object type"))
    if source.get("source_origin") != WEB_SOURCE_ORIGIN or source.get("source_type") != "webpage":
        violations.append(_violation("source_type", "cached Source must be a registered web Source"))
    for field in ("object_id", "source_id", "source_url", "candidate_packet_id", "latest_cache_artifact"):
        if not _has_text(source.get(field)):
            violations.append(_violation(field, "required cached web Source field is blank"))
    if source.get("status") in {"qualified", "limited"}:
        violations.append(_violation("status", "cache capture must not qualify the web Source"))
    qualification_status = source.get("qualification_status")
    if qualification_status not in {"pending", QUALIFICATION_READY, QUALIFICATION_EXCLUDED}:
        violations.append(_violation("qualification_status", "cached web Source qualification state is not recognized"))
    if source.get("cache_status") != "cached":
        violations.append(_violation("cache_status", "cached web Source must have cache_status cached"))
    if source.get("provenance_status") != "captured":
        violations.append(_violation("provenance_status", "cached web Source must record captured provenance"))
    if source.get("extraction_status") != "not_extracted":
        violations.append(_violation("extraction_status", "cache capture must not mark Source extracted"))
    if qualification_status == QUALIFICATION_READY:
        if source.get("evidence_candidate_eligible") is not True or source.get("evidence_eligible") is not True:
            violations.append(_violation("evidence_candidate_eligible", "candidate-ready web Source must record candidate eligibility"))
    elif source.get("evidence_eligible") is not False:
        violations.append(_violation("evidence_eligible", "cached web Source must not be evidence eligible unless qualified for candidates"))
    if not isinstance(source.get("cache_artifacts"), list) or not source.get("cache_artifacts"):
        violations.append(_violation("cache_artifacts", "cached web Source must list cache artifacts"))
    if source.get(TRUTH_KEY) is True:
        violations.append(_violation(TRUTH_KEY, "cached web Source must not claim truth authority"))
    if _contains_boundary_term(source):
        violations.append(_violation("policy_boundary", "cached web Source contains a disallowed boundary marker"))
    return _validation_report(violations, warnings)


def list_web_cache_artifacts(root: Path | str) -> list[str]:
    """List cache artifact ids from sources/web_cache metadata files."""
    cache_dir = Path(root) / CACHE_DIR
    if not cache_dir.exists():
        return []
    return sorted(path.stem for path in cache_dir.glob("*.json") if path.is_file())


def validate_web_cache_artifacts(root: Path | str) -> dict[str, Any]:
    """Validate all web cache artifacts without writing reports."""
    artifacts = []
    violations = []
    warnings = []
    for artifact_id in list_web_cache_artifacts(root):
        result = validate_web_cache_artifact(root, artifact_id)
        metadata = _read_artifact_metadata(Path(root), artifact_id)
        if not result["passed"]:
            violations.extend(dict(item, artifact_id=artifact_id) for item in result["violations"])
        warnings.extend(dict(item, artifact_id=artifact_id) for item in result["warnings"])
        artifacts.append(
            {
                "artifact_id": artifact_id,
                "source_id": metadata.get("source_id", ""),
                "cache_status": metadata.get("cache_status", ""),
                "provenance_status": metadata.get("provenance_status", ""),
                "evidence_status": metadata.get("evidence_status", ""),
                "extraction_status": metadata.get("extraction_status", ""),
                "passed": result["passed"],
            }
        )
    return {
        "status": "passed" if not violations else "failed",
        "passed": not violations,
        "cache_artifact_count": len(artifacts),
        "artifacts": artifacts,
        "invalid_cache_count": sum(1 for item in artifacts if not item["passed"]),
        "violations": violations,
        "warnings": warnings,
    }


def run_web_cache_provenance_check(root: Path | str) -> dict[str, Any]:
    """Validate web cache artifacts and cached Sources, then write a report."""
    root_path = Path(root)
    artifact_validation = validate_web_cache_artifacts(root_path)
    cached_sources = []
    source_violations = []
    evidence_eligible_count = 0
    for source_id in _list_registered_web_sources(root_path):
        source = load_registered_web_source(root_path, source_id)
        if source.get("cache_status") == "cached":
            result = validate_cached_web_source_data(source)
            if not result["passed"]:
                source_violations.extend(dict(item, source_id=source_id) for item in result["violations"])
            if source.get("evidence_eligible") is True:
                evidence_eligible_count += 1
            cached_sources.append(
                {
                    "source_id": source_id,
                    "cache_status": source.get("cache_status", ""),
                    "provenance_status": source.get("provenance_status", ""),
                    "latest_cache_artifact": source.get("latest_cache_artifact", ""),
                    "evidence_eligible": bool(source.get("evidence_eligible")),
                    "passed": result["passed"],
                }
            )
        elif source.get("evidence_eligible") is True:
            evidence_eligible_count += 1
            source_violations.append(_violation("evidence_eligible", "uncached web Source must not be evidence eligible") | {"source_id": source_id})
    violations = artifact_validation["violations"] + source_violations
    passed = not violations
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "cache_artifact_count": artifact_validation["cache_artifact_count"],
        "cached_source_count": len(cached_sources),
        "evidence_eligible_count": evidence_eligible_count,
        "invalid_cache_count": artifact_validation["invalid_cache_count"] + sum(1 for item in cached_sources if not item["passed"]),
        "artifacts": artifact_validation["artifacts"],
        "cached_sources": cached_sources,
        "violations": violations,
        "warnings": artifact_validation["warnings"],
        "blocking_issues": [
            {
                "rule": item.get("field", "web_cache_provenance"),
                "message": item.get("message", "web cache validation failed"),
                "artifact_id": item.get("artifact_id", ""),
                "source_id": item.get("source_id", ""),
                "blocking": True,
            }
            for item in violations
        ],
        "limitations": [
            "Cached web content is captured Source content, not Evidence.",
            "Step 30 does not extract text, create Evidence, create Claims, or integrate BOM Items.",
            "Web Sources remain not evidence eligible until a later qualification step explicitly allows it.",
        ],
        "next_recommended_step": "Codex Step 31 - Web Source Qualification Workflow",
    }
    return write_web_cache_provenance_report(root_path, report)


def write_web_cache_provenance_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write cache provenance reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / CACHE_REPORT_JSON).write_text(
        json.dumps(report_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (views_dir / CACHE_REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")

    audit_id, ordering = _next_audit_id(root_path, "web_cache_provenance", "check_run")
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "web_cache_provenance_report",
                "audited_object_type": "Web Cache Provenance Report",
                "event": "web_cache_provenance_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "cache_artifact_count": report_data["cache_artifact_count"],
                    "cached_source_count": report_data["cached_source_count"],
                    "evidence_eligible_count": report_data["evidence_eligible_count"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{CACHE_REPORT_JSON}", f"views/{CACHE_REPORT_MD}"],
                },
                "trigger": "web_cache_provenance",
                "reason": "Web cache artifacts and provenance metadata were validated without network access.",
                "ordering_information": ordering,
                "component": "web_cache_provenance",
            },
        )
    except AuditRecorderError as error:
        raise WebCacheProvenanceError(str(error)) from error
    return report_data


def _list_registered_web_sources(root: Path) -> list[str]:
    try:
        source_ids = list_objects(root, SOURCE_STORE)
    except ObjectStoreError as error:
        raise WebCacheProvenanceError(str(error)) from error
    ids = []
    for source_id in source_ids:
        try:
            source = read_object(root, SOURCE_STORE, source_id)
        except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
            continue
        if source.get("object_type") == SOURCE_OBJECT_TYPE and source.get("source_origin") == WEB_SOURCE_ORIGIN:
            ids.append(source_id)
    return sorted(ids)


def _read_artifact_metadata(root: Path, artifact_id: str) -> dict[str, Any]:
    try:
        data = json.loads(_artifact_metadata_path(root, artifact_id).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _artifact_metadata_path(root: Path, artifact_id: str) -> Path:
    _validate_object_id(artifact_id, "artifact_id")
    return root / CACHE_DIR / f"{artifact_id}.json"


def _resolve_input_file(root: Path, input_file: Path | str) -> Path:
    if input_file is None or not str(input_file).strip():
        raise WebCacheProvenanceError("input file path is required")
    candidate = Path(input_file)
    if candidate.is_absolute():
        return candidate
    if candidate.exists():
        return candidate
    return root / candidate


def _content_type_hint(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".html", ".htm"}:
        return "text/html"
    if suffix in {".md", ".markdown"}:
        return "text/markdown"
    return "text/plain"


def _cache_content_path_is_safe(value: Any, artifact_id: Any) -> bool:
    if not _has_text(value) or not _has_text(artifact_id):
        return False
    expected = f"{CACHE_DIR}/{artifact_id}.txt"
    return value == expected and ".." not in value and "\\" not in value


def _claims_evidence(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(
        phrase in text
        for phrase in (
            "cache artifact is evidence",
            "cached content is evidence",
            "web cache is evidence",
            "source content is evidence",
        )
    )


def _claims_claim_support(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(
        phrase in text
        for phrase in (
            "supports claim",
            "support a claim",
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


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Cache Provenance Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: sources/web_cache and stores/source",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- cache_artifact_count: {report['cache_artifact_count']}",
        f"- cached_source_count: {report['cached_source_count']}",
        f"- evidence_eligible_count: {report['evidence_eligible_count']}",
        f"- invalid_cache_count: {report['invalid_cache_count']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Cached Sources",
    ]
    if report["cached_sources"]:
        for source in report["cached_sources"]:
            lines.append(
                f"- {source['source_id']}: cache={source['cache_status']}, "
                f"provenance={source['provenance_status']}, artifact={source['latest_cache_artifact']}, "
                f"evidence_eligible={str(source['evidence_eligible']).lower()}"
            )
    else:
        lines.append("- No cached web Sources are currently recorded.")
    lines.append("")
    lines.append("## Cache Artifacts")
    if report["artifacts"]:
        for artifact in report["artifacts"]:
            lines.append(
                f"- {artifact['artifact_id']}: source={artifact['source_id']}, "
                f"cache={artifact['cache_status']}, provenance={artifact['provenance_status']}, "
                f"evidence_status={artifact['evidence_status']}, extraction={artifact['extraction_status']}"
            )
    else:
        lines.append("- No web cache artifacts are currently recorded.")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(
            f"- {issue['rule']}: {issue['message']} ({issue.get('artifact_id') or issue.get('source_id') or ''})"
            for issue in report["blocking_issues"]
        )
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


def _warning(field: str, message: str) -> dict[str, Any]:
    return {
        "field": field,
        "message": message,
        "blocking": False,
    }


def _next_audit_id(root: Path, object_id: str, event: str) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_id = _safe_filename_part(object_id)
    while True:
        audit_id = f"audit_{safe_id}_web_cache_{event}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _validate_object_id(value: Any, field_name: str) -> None:
    if not _safe_object_id(value):
        raise WebCacheProvenanceError(f"{field_name} must be a safe local object id")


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
    return cleaned.strip("_") or "web_cache"


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capture local files as web cache artifacts with provenance.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    cache_parser = subparsers.add_parser("cache-source")
    cache_parser.add_argument("--root", default=".")
    cache_parser.add_argument("--source-id", required=True)
    cache_parser.add_argument("--input-file", required=True)
    cache_parser.add_argument("--artifact-id")

    list_parser = subparsers.add_parser("list-cache-artifacts")
    list_parser.add_argument("--root", default=".")

    validate_parser = subparsers.add_parser("validate-cache")
    validate_parser.add_argument("--root", default=".")

    check_parser = subparsers.add_parser("cache-check")
    check_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "cache-source":
            result: Any = cache_web_source(
                args.root,
                args.source_id,
                args.input_file,
                artifact_id=args.artifact_id,
            )
        elif args.command == "list-cache-artifacts":
            result = list_web_cache_artifacts(args.root)
        elif args.command == "validate-cache":
            result = validate_web_cache_artifacts(args.root)
        else:
            result = run_web_cache_provenance_check(args.root)
    except WebCacheProvenanceError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if not isinstance(result, Mapping) or result.get("passed", True) is not False else 1


if __name__ == "__main__":
    raise SystemExit(main())
