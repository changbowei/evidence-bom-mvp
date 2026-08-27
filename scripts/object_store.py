"""Minimal local object store utilities for the Evidence BOM MVP."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from scripts.policy_validator import (
    DEFAULT_SEVERITY,
    Violation,
    build_validation_report,
    load_forbidden_terms,
)


STORE_OBJECT_TYPES = {
    "source": ("Source",),
    "evidence": ("Evidence",),
    "claim": ("Claim",),
    "bom": ("BOM Item",),
    "conflict": ("Conflict",),
    "unknown_gap": ("Unknown Value", "Gap Report"),
    "review": ("Human Review Decision", "Review Packet", "Review Decision", "Review Application"),
    "lifecycle": ("Candidate Lifecycle",),
    "audit": ("Audit Event",),
}

REQUIRED_FIELDS = ("object_type", "object_id", "status")


class ObjectStoreError(ValueError):
    """Raised when an object store operation violates MVP conventions."""


def create_object(
    root: Path | str,
    store_name: str,
    object_id: str,
    object_data: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate and write an object to stores/<store_name>/<object_id>.json."""
    store_path = _store_path(root, store_name)
    validated = _validate_object_data(root, store_name, object_id, object_data)

    store_path.mkdir(parents=True, exist_ok=True)
    object_path = _object_path(store_path, object_id)
    object_path.write_text(
        json.dumps(validated, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return validated


def read_object(root: Path | str, store_name: str, object_id: str) -> dict[str, Any]:
    """Read and validate an object from its store."""
    store_path = _store_path(root, store_name)
    object_path = _object_path(store_path, object_id)
    data = json.loads(object_path.read_text(encoding="utf-8"))
    return _validate_object_data(root, store_name, object_id, data)


def list_objects(root: Path | str, store_name: str) -> list[str]:
    """List object ids for JSON object files in a store."""
    store_path = _store_path(root, store_name)
    if not store_path.exists():
        return []
    return sorted(path.stem for path in store_path.glob("*.json") if path.is_file())


def validate_object_store(root: Path | str, store_name: str) -> dict[str, Any]:
    """Validate every JSON object file in a store."""
    store_path = _store_path(root, store_name)
    object_ids = list_objects(root, store_name)
    for object_id in object_ids:
        read_object(root, store_name, object_id)
    return {
        "store_name": store_name,
        "store_path": store_path.as_posix(),
        "object_count": len(object_ids),
        "valid": True,
    }


def _validate_object_data(
    root: Path | str,
    store_name: str,
    object_id: str,
    object_data: Mapping[str, Any],
) -> dict[str, Any]:
    if not isinstance(object_data, Mapping):
        raise ObjectStoreError("object data must be a mapping")

    _store_path(root, store_name)
    _validate_object_id(object_id)

    missing = [field for field in REQUIRED_FIELDS if field not in object_data]
    if missing:
        raise ObjectStoreError(f"missing required field: {missing[0]}")

    if object_data["object_id"] != object_id:
        raise ObjectStoreError("object_id must match target file id")

    allowed_types = STORE_OBJECT_TYPES[store_name]
    if object_data["object_type"] not in allowed_types:
        raise ObjectStoreError("object_type does not match target store")

    serialized = json.dumps(object_data, sort_keys=True)
    report = _scan_serialized_object(
        root=root,
        object_path=f"stores/{store_name}/{object_id}.json",
        serialized=serialized,
    )
    if not report["passed"]:
        raise ObjectStoreError(
            f"forbidden policy match in object content: {report['violations']}"
        )

    return dict(object_data)


def _scan_serialized_object(root: Path | str, object_path: str, serialized: str) -> dict:
    terms = _load_policy_terms(root)
    violations: list[Violation] = []
    for line_number, line in enumerate(serialized.splitlines() or [serialized], start=1):
        for term in terms:
            if term in line:
                violations.append(
                    Violation(
                        path=object_path,
                        line_number=line_number,
                        matched_term=term,
                        severity=DEFAULT_SEVERITY,
                        blocks_release=True,
                    )
                )
    return build_validation_report(violations)


def _load_policy_terms(root: Path | str) -> list[str]:
    root_policy = Path(root) / "policies" / "forbidden_terms.md"
    if root_policy.is_file():
        return load_forbidden_terms(root_policy)

    repo_policy = Path(__file__).resolve().parents[1] / "policies" / "forbidden_terms.md"
    return load_forbidden_terms(repo_policy)


def _store_path(root: Path | str, store_name: str) -> Path:
    if store_name not in STORE_OBJECT_TYPES:
        raise ObjectStoreError("unknown store name")
    return Path(root) / "stores" / store_name


def _object_path(store_path: Path, object_id: str) -> Path:
    _validate_object_id(object_id)
    return store_path / f"{object_id}.json"


def _validate_object_id(object_id: str) -> None:
    if not isinstance(object_id, str) or not object_id:
        raise ObjectStoreError("object_id must be a non-empty string")
    if object_id in {".", ".."}:
        raise ObjectStoreError("object_id cannot be a path segment")
    if "/" in object_id or "\\" in object_id:
        raise ObjectStoreError("object_id cannot contain path separators")
    if object_id.startswith("."):
        raise ObjectStoreError("object_id cannot be hidden path syntax")
