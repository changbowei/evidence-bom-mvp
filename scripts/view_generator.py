"""Generated conceptual views for the Evidence BOM MVP."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event, list_audit_events
from scripts.object_store import ObjectStoreError, list_objects, read_object


VIEW_DIR = "views"
VIEW_FILES = {
    "evidence_bom_view": "evidence_bom_view.md",
    "source_view": "source_view.md",
    "evidence_view": "evidence_view.md",
    "claim_view": "claim_view.md",
    "bom_item_view": "bom_item_view.md",
    "material_view": "material_view.md",
    "unknown_gap_view": "unknown_gap_view.md",
    "conflict_view": "conflict_view.md",
    "review_view": "review_view.md",
    "audit_view": "audit_view.md",
    "downstream_handoff_view": "downstream_handoff_view.md",
}


class ViewGeneratorError(ValueError):
    """Raised when generated view creation violates MVP conventions."""


def generate_views(root: Path | str) -> list[str]:
    """Generate all conceptual Markdown views from object stores."""
    generators: Sequence[Callable[[Path | str, bool], Path]] = (
        _generate_evidence_bom_view,
        _generate_source_view,
        _generate_evidence_view,
        _generate_claim_view,
        _generate_bom_item_view,
        _generate_material_view,
        _generate_unknown_gap_view,
        _generate_conflict_view,
        _generate_review_view,
        _generate_audit_view,
        _generate_downstream_handoff_view,
    )
    paths = [generator(root, False) for generator in generators]
    _append_view_audit(root, "generated_views", [path.name for path in paths])
    return [path.as_posix() for path in paths]


def generate_evidence_bom_view(root: Path | str) -> Path:
    return _generate_evidence_bom_view(root, True)


def generate_source_view(root: Path | str) -> Path:
    return _generate_source_view(root, True)


def generate_evidence_view(root: Path | str) -> Path:
    return _generate_evidence_view(root, True)


def generate_claim_view(root: Path | str) -> Path:
    return _generate_claim_view(root, True)


def generate_bom_item_view(root: Path | str) -> Path:
    return _generate_bom_item_view(root, True)


def generate_material_view(root: Path | str) -> Path:
    return _generate_material_view(root, True)


def generate_unknown_gap_view(root: Path | str) -> Path:
    return _generate_unknown_gap_view(root, True)


def generate_conflict_view(root: Path | str) -> Path:
    return _generate_conflict_view(root, True)


def generate_review_view(root: Path | str) -> Path:
    return _generate_review_view(root, True)


def generate_audit_view(root: Path | str) -> Path:
    return _generate_audit_view(root, True)


def generate_downstream_handoff_view(root: Path | str) -> Path:
    return _generate_downstream_handoff_view(root, True)


def list_generated_views(root: Path | str) -> list[str]:
    """List generated view file names."""
    view_dir = Path(root) / VIEW_DIR
    if not view_dir.exists():
        return []
    return sorted(path.name for path in view_dir.glob("*.md") if path.is_file())


def _generate_evidence_bom_view(root: Path | str, audit: bool) -> Path:
    root_path = Path(root)
    items = _store_objects(root, "bom")
    rows = []
    for item in items:
        material_group = _mapping(item.get("material_field_group"))
        rows.append(
            [
                item.get("object_id"),
                item.get("item_name"),
                item.get("item_role"),
                _material_status(item, material_group),
                _material_name_display(root_path, item, material_group),
                _fmt(_material_list(item, material_group, "material_claims")),
                _fmt(_material_list(item, material_group, "material_evidence")),
                _fmt(_material_list(item, material_group, "material_conflicts", "conflict_links")),
                _material_unknown_display(item, material_group),
                _fmt(item.get("gap_links")),
                _fmt(item.get("supporting_claims")),
            ]
        )
    content = _view_document(
        "Evidence BOM View",
        [
            "This is a generated view.",
            "This is not source of truth.",
            "Corrections must target underlying objects.",
            "Supporting Claims are required.",
            "Unknowns, Conflicts, Gaps, and material limitations remain visible.",
            "",
            _table(
                [
                    "BOM Item id",
                    "item name",
                    "item role",
                    "material_status",
                    "material_name",
                    "material_claims",
                    "material_evidence",
                    "material_conflicts",
                    "material_unknown",
                    "gap_links",
                    "supporting Claims",
                ],
                rows,
            ),
        ],
    )
    return _write_view(root, "evidence_bom_view", content, audit)


def _generate_source_view(root: Path | str, audit: bool) -> Path:
    rows = [
        [
            obj.get("object_id"),
            obj.get("status"),
            obj.get("source_type"),
            obj.get("file_reference"),
            obj.get("target_device_context"),
            obj.get("applicability"),
            obj.get("source_quality_note"),
        ]
        for obj in _store_objects(root, "source")
    ]
    content = _view_document(
        "Source View",
        [
            "Source is not Evidence.",
            "Source cannot directly create BOM Item.",
            "",
            _table(
                [
                    "Source id",
                    "status",
                    "source type",
                    "file reference",
                    "target context",
                    "applicability",
                    "quality note",
                ],
                rows,
            ),
        ],
    )
    return _write_view(root, "source_view", content, audit)


def _generate_evidence_view(root: Path | str, audit: bool) -> Path:
    rows = [
        [
            obj.get("object_id"),
            obj.get("status"),
            obj.get("source_id"),
            obj.get("source_location"),
            obj.get("modality"),
            obj.get("directness"),
            obj.get("quality"),
            _fmt(obj.get("supported_claims")),
        ]
        for obj in _store_objects(root, "evidence")
    ]
    content = _view_document(
        "Evidence View",
        [
            "Evidence supports Claims.",
            "Evidence does not directly support BOM Items.",
            "Citation-only Evidence is invalid.",
            "",
            _table(
                [
                    "Evidence id",
                    "status",
                    "Source id",
                    "Source Location",
                    "modality",
                    "directness",
                    "quality",
                    "supported Claims",
                ],
                rows,
            ),
        ],
    )
    return _write_view(root, "evidence_view", content, audit)


def _generate_claim_view(root: Path | str, audit: bool) -> Path:
    rows = [
        [
            obj.get("object_id"),
            obj.get("status"),
            obj.get("claim_type"),
            obj.get("target_field_or_relation"),
            obj.get("claim_value"),
            obj.get("applicability"),
            _fmt(obj.get("supporting_evidence")),
            _fmt(obj.get("related_bom_items")),
        ]
        for obj in _store_objects(root, "claim")
    ]
    content = _view_document(
        "Claim View",
        [
            "Claim is not BOM Item.",
            "",
            _table(
                [
                    "Claim id",
                    "Claim status",
                    "Claim type",
                    "target field or relation",
                    "Claim value",
                    "applicability",
                    "supporting Evidence",
                    "related BOM Items",
                ],
                rows,
            ),
        ],
    )
    return _write_view(root, "claim_view", content, audit)


def _generate_bom_item_view(root: Path | str, audit: bool) -> Path:
    rows = [
        [
            obj.get("object_id"),
            obj.get("status"),
            obj.get("derivation_mode"),
            _fmt(obj.get("supporting_claims")),
            _fmt(obj.get("material_field_group")),
            _fmt(obj.get("material_unknown")),
            _fmt(obj.get("unknown_values")),
            _fmt(obj.get("gap_links")),
            _fmt(obj.get("conflict_links")),
            _fmt(obj.get("human_review_decisions")),
            _fmt(obj.get("candidate_lifecycle")),
        ]
        for obj in _store_objects(root, "bom")
    ]
    content = _view_document(
        "BOM Item View",
        [
            "Candidate, inferred, rejected, and deferred status remains visible.",
            "",
            _table(
                [
                    "BOM Item id",
                    "status",
                    "derivation mode",
                    "supporting Claims",
                    "material_field_group",
                    "material_unknown",
                    "Unknown links",
                    "Gap links",
                    "Conflict links",
                    "Human Review references",
                    "Candidate Lifecycle references",
                ],
                rows,
            ),
        ],
    )
    return _write_view(root, "bom_item_view", content, audit)


def _generate_material_view(root: Path | str, audit: bool) -> Path:
    root_path = Path(root)
    rows = []
    for obj in _store_objects(root, "bom"):
        group = _mapping(obj.get("material_field_group"))
        rows.append(
            [
                obj.get("object_id"),
                _material_field_display(root_path, obj, group, "material_category"),
                _material_field_display(root_path, obj, group, "material_name"),
                _material_field_display(root_path, obj, group, "material_grade"),
                _material_field_display(root_path, obj, group, "material_composition"),
                _material_field_display(root_path, obj, group, "coating_surface_finish"),
                _fmt(group.get("material_status")),
                _fmt(group.get("material_confidence")),
                _fmt(group.get("material_applicability")),
                _fmt(group.get("material_claims")),
                _fmt(group.get("material_evidence")),
                _material_unknown_display(obj, group),
                _fmt(group.get("material_conflicts")),
                _fmt(group.get("material_gaps")),
            ]
        )
    content = _view_document(
        "Material View",
        [
            "Material uncertainty remains visible.",
            "",
            _table(
                [
                    "BOM Item id",
                    "material category",
                    "material name",
                    "material grade",
                    "composition",
                    "coating / surface finish",
                    "material status",
                    "material confidence",
                    "material applicability",
                    "material claims",
                    "material evidence",
                    "material unknown",
                    "material conflicts",
                    "material gaps",
                ],
                rows,
            ),
        ],
    )
    return _write_view(root, "material_view", content, audit)


def _generate_unknown_gap_view(root: Path | str, audit: bool) -> Path:
    unknown_rows = []
    gap_rows = []
    for obj in _store_objects(root, "unknown_gap"):
        if obj.get("object_type") == "Unknown Value":
            unknown_rows.append(
                [
                    obj.get("object_id"),
                    obj.get("status"),
                    obj.get("unknown_target"),
                    obj.get("affected_field_or_relation"),
                    obj.get("unknown_reason"),
                    _fmt(obj.get("related_objects")),
                ]
            )
        elif obj.get("object_type") == "Gap Report":
            gap_rows.append(
                [
                    obj.get("object_id"),
                    obj.get("status"),
                    obj.get("gap_target"),
                    obj.get("gap_type"),
                    obj.get("missingness_description"),
                    obj.get("impact"),
                    _fmt(obj.get("related_objects")),
                ]
            )
    content = _view_document(
        "Unknown / Gap View",
        [
            "Unknown Values and Gap Reports are shown separately.",
            "Gap Report does not replace Unknown Value, and Unknown Value does not replace Gap Report.",
            "",
            "## Unknown Values",
            _table(
                [
                    "Unknown id",
                    "status",
                    "unknown target",
                    "affected field or relation",
                    "unknown reason",
                    "related objects",
                ],
                unknown_rows,
            ),
            "",
            "## Gap Reports",
            _table(
                [
                    "Gap id",
                    "status",
                    "gap target",
                    "gap type",
                    "missingness description",
                    "impact",
                    "related objects",
                ],
                gap_rows,
            ),
        ],
    )
    return _write_view(root, "unknown_gap_view", content, audit)


def _generate_conflict_view(root: Path | str, audit: bool) -> Path:
    rows = [
        [
            obj.get("object_id"),
            obj.get("status"),
            _fmt(obj.get("conflicting_claims")),
            _fmt(obj.get("preferred_claim")),
            _fmt(obj.get("resolution_rationale")),
            _fmt(obj.get("remaining_uncertainty")),
        ]
        for obj in _store_objects(root, "conflict")
    ]
    content = _view_document(
        "Conflict View",
        [
            "Conflict view preserves all Conflicting Claims and does not display only the Preferred Claim.",
            "",
            _table(
                [
                    "Conflict id",
                    "status",
                    "Conflicting Claims",
                    "Preferred Claim",
                    "Resolution Rationale",
                    "remaining uncertainty",
                ],
                rows,
            ),
        ],
    )
    return _write_view(root, "conflict_view", content, audit)


def _generate_review_view(root: Path | str, audit: bool) -> Path:
    rows = [
        [
            obj.get("object_id"),
            obj.get("status"),
            obj.get("review_target"),
            obj.get("object_type_reviewed"),
            obj.get("decision"),
            obj.get("reason"),
            _fmt(obj.get("evidence_considered")),
            _fmt(obj.get("state_effect")),
            obj.get("audit_requirement"),
        ]
        for obj in _store_objects(root, "review")
    ]
    content = _view_document(
        "Review View",
        [
            "Review is structured object update, not free-text table repair.",
            "",
            _table(
                [
                    "Review id",
                    "status",
                    "review target",
                    "object type reviewed",
                    "decision",
                    "reason",
                    "evidence considered",
                    "state effect",
                    "audit requirement",
                ],
                rows,
            ),
        ],
    )
    return _write_view(root, "review_view", content, audit)


def _generate_audit_view(root: Path | str, audit: bool) -> Path:
    rows = [
        [
            obj.get("object_id"),
            obj.get("audited_object"),
            obj.get("event"),
            _fmt(obj.get("prior_state")),
            _fmt(obj.get("resulting_state")),
            obj.get("trigger"),
            obj.get("reason"),
            obj.get("ordering_information"),
        ]
        for obj in list_audit_events(root)
    ]
    content = _view_document(
        "Audit View",
        [
            "Audit is append-only conceptual history, not a debug log.",
            "",
            _table(
                [
                    "Audit id",
                    "audited object",
                    "event",
                    "prior_state",
                    "resulting_state",
                    "trigger",
                    "reason",
                    "ordering information",
                ],
                rows,
            ),
        ],
    )
    return _write_view(root, "audit_view", content, audit)


def _generate_downstream_handoff_view(root: Path | str, audit: bool) -> Path:
    claims = _store_objects(root, "claim")
    source_notes = [
        claim
        for claim in claims
        if str(claim.get("claim_type", "")).strip() == "source-explicit process-related"
    ]
    rows = []
    for item in _store_objects(root, "bom"):
        group = _mapping(item.get("material_field_group"))
        rows.append(
            [
                item.get("object_id"),
                item.get("item_name"),
                item.get("applicability"),
                _fmt(group),
                _fmt(item.get("material_unknown")),
                _fmt(item.get("conflict_links")),
                _fmt(item.get("gap_links")),
                _fmt(item.get("human_review_decisions")),
            ]
        )
    note_rows = [
        [
            claim.get("object_id"),
            claim.get("status"),
            claim.get("claim_statement"),
            _fmt(claim.get("supporting_evidence")),
            claim.get("applicability"),
        ]
        for claim in source_notes
    ]
    content = _view_document(
        "Downstream Handoff View",
        [
            "This handoff preserves applicability, limitations, material uncertainty, Conflicts, and Gaps.",
            "Source-explicit process-related information is shown only as Claims.",
            "",
            "## BOM Items and Material State",
            _table(
                [
                    "BOM Item",
                    "item name",
                    "applicability",
                    "material field group",
                    "material Unknown",
                    "material Conflict / item Conflict",
                    "material Gap / item Gap",
                    "review references",
                ],
                rows,
            ),
            "",
            "## Source-Explicit Process-Related Claims",
            _table(
                [
                    "Claim id",
                    "status",
                    "claim statement",
                    "supporting Evidence",
                    "applicability",
                ],
                note_rows,
            ),
        ],
    )
    return _write_view(root, "downstream_handoff_view", content, audit)


def _view_document(title: str, body: Sequence[str]) -> str:
    lines = [
        f"# {title}",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: stores",
        "do_not_edit_as_truth: true",
        "",
    ]
    lines.extend(body)
    return "\n".join(lines).rstrip() + "\n"


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    if not rows:
        lines.append("| " + " | ".join(["No objects"] + ["" for _ in headers[1:]]) + " |")
        return "\n".join(lines)
    for row in rows:
        padded = list(row) + ["" for _ in range(max(0, len(headers) - len(row)))]
        lines.append("| " + " | ".join(_cell(value) for value in padded[: len(headers)]) + " |")
    return "\n".join(lines)


def _cell(value: Any) -> str:
    return _fmt(value).replace("|", "\\|").replace("\n", " ")


def _fmt(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True)


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _material_status(item: Mapping[str, Any], group: Mapping[str, Any]) -> str:
    status = group.get("material_status")
    if isinstance(status, str) and status.strip():
        return status
    unknown = _mapping(group.get("material_unknown", item.get("material_unknown")))
    unknown_status = unknown.get("status")
    if isinstance(unknown_status, str) and unknown_status.strip():
        return "material_unknown"
    return ""


def _material_name_display(root: Path, item: Mapping[str, Any], group: Mapping[str, Any]) -> str:
    status = _material_status(item, group)
    if status == "material_conflict":
        values = _material_conflict_values(root, item, group)
        if values:
            return " / ".join(values)
    name = _material_value_display(group.get("material_name"))
    if name:
        return name
    if status == "material_unknown":
        return "UNKNOWN"
    if status == "material_conflict":
        return "conflicting"
    return ""


def _material_field_display(
    root: Path,
    item: Mapping[str, Any],
    group: Mapping[str, Any],
    field_name: str,
) -> str:
    if field_name == "material_name" and _material_status(item, group) == "material_conflict":
        values = _material_conflict_values(root, item, group)
        if values:
            return "conflicting: " + " / ".join(values)
    return _material_value_display(group.get(field_name))


def _material_value_display(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return " / ".join(str(item) for item in value if str(item).strip())
    if isinstance(value, Mapping):
        candidates = value.get("candidate_values")
        if isinstance(candidates, Sequence) and not isinstance(candidates, (str, bytes, bytearray)):
            return " / ".join(str(item) for item in candidates if str(item).strip())
        status = str(value.get("status", "")).strip()
        reason = str(value.get("unknown_reason", "")).strip()
        if status == "unknown" and reason:
            return f"unknown: {reason}"
        if status == "conflicting":
            return "conflicting"
        for key in ("value", "material_name", "name"):
            text = str(value.get(key, "")).strip()
            if text:
                return text
    return _fmt(value)


def _material_unknown_display(item: Mapping[str, Any], group: Mapping[str, Any]) -> str:
    unknown = group.get("material_unknown", item.get("material_unknown"))
    if isinstance(unknown, Mapping):
        status = str(unknown.get("status", "")).strip()
        reason = str(unknown.get("unknown_reason", "")).strip()
        target = str(unknown.get("unknown_target", "")).strip()
        affected = unknown.get("affected_fields")
        parts = []
        if status:
            parts.append(status)
        if reason:
            parts.append(reason)
        if target:
            parts.append(f"target: {target}")
        if affected:
            parts.append(f"affected: {_fmt(affected)}")
        return "; ".join(parts)
    text = str(unknown or "").strip()
    if text:
        return text
    status = _material_status(item, group)
    if status == "material_unknown":
        return "UNKNOWN"
    if status == "material_conflict":
        return "conflicting"
    return ""


def _material_list(
    item: Mapping[str, Any],
    group: Mapping[str, Any],
    group_key: str,
    item_key: str | None = None,
) -> Any:
    value = group.get(group_key)
    if value:
        return value
    return item.get(item_key or group_key, [])


def _material_conflict_values(root: Path, item: Mapping[str, Any], group: Mapping[str, Any]) -> list[str]:
    values: list[str] = []
    name = group.get("material_name")
    if isinstance(name, Mapping):
        candidates = name.get("candidate_values")
        if isinstance(candidates, Sequence) and not isinstance(candidates, (str, bytes, bytearray)):
            values.extend(str(candidate) for candidate in candidates if str(candidate).strip())

    conflict_ids = _material_list(item, group, "material_conflicts", "conflict_links")
    if isinstance(conflict_ids, str):
        conflict_ids = [conflict_ids]
    if isinstance(conflict_ids, Sequence):
        for conflict_id in conflict_ids:
            if not isinstance(conflict_id, str) or not conflict_id.strip():
                continue
            try:
                conflict = read_object(root, "conflict", conflict_id)
            except (FileNotFoundError, ObjectStoreError):
                continue
            conflict_values = conflict.get("conflicting_values")
            if isinstance(conflict_values, Sequence) and not isinstance(conflict_values, (str, bytes, bytearray)):
                values.extend(str(value) for value in conflict_values if str(value).strip())

    seen = set()
    deduped = []
    for value in values:
        if value not in seen:
            seen.add(value)
            deduped.append(value)
    return deduped


def _store_objects(root: Path | str, store_name: str) -> list[dict[str, Any]]:
    try:
        return [read_object(root, store_name, object_id) for object_id in list_objects(root, store_name)]
    except (FileNotFoundError, ObjectStoreError) as error:
        raise ViewGeneratorError(str(error)) from error


def _write_view(root: Path | str, view_key: str, content: str, audit: bool) -> Path:
    if view_key not in VIEW_FILES:
        raise ViewGeneratorError("unknown view key")
    view_dir = Path(root) / VIEW_DIR
    view_dir.mkdir(parents=True, exist_ok=True)
    path = view_dir / VIEW_FILES[view_key]
    path.write_text(content, encoding="utf-8")
    if audit:
        _append_view_audit(root, view_key, [path.name])
    return path


def _append_view_audit(root: Path | str, view_key: str, view_files: Sequence[str]) -> dict[str, Any]:
    audit_id, ordering = _next_audit_id(root, view_key)
    event = {
        "object_type": "Audit Event",
        "object_id": audit_id,
        "status": "recorded",
        "audited_object": view_key,
        "audited_object_type": "Generated View",
        "event": "view_generated",
        "prior_state": {"view_key": view_key, "status": "not_generated_in_this_run"},
        "resulting_state": {
            "view_key": view_key,
            "view_files": list(view_files),
            "generated_view": True,
            "source_of_truth": False,
            "generated_from": "stores",
        },
        "trigger": "view_generator",
        "reason": "Generated conceptual views from object stores.",
        "ordering_information": ordering,
        "component": "view_generator",
    }
    try:
        return append_audit_event(root, event)
    except AuditRecorderError as error:
        raise ViewGeneratorError(str(error)) from error


def _next_audit_id(root: Path | str, view_key: str) -> tuple[str, int]:
    audit_dir = Path(root) / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_key = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in view_key)
    while True:
        audit_id = f"audit_{safe_key}_view_generated_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate conceptual Markdown views.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate_parser = subparsers.add_parser("generate-views")
    generate_parser.add_argument("--root", default=".")

    list_parser = subparsers.add_parser("list-views")
    list_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "generate-views":
            result: Any = generate_views(args.root)
        else:
            result = list_generated_views(args.root)
    except ViewGeneratorError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
