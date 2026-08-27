"""Policy loading and forbidden pattern validation for the Evidence BOM MVP."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Sequence


RULE_NAME = "forbidden_pattern_policy"
DEFAULT_POLICY_PATH = Path("policies/forbidden_terms.md")
DEFAULT_SCAN_TARGETS = ("stores", "views", "cli", "scripts")
DEFAULT_EXCLUDED_AREAS = (
    "docs/design",
    "policies",
    "tests",
    ".git",
    "__pycache__",
)
DEFAULT_SEVERITY = "critical"


@dataclass(frozen=True)
class Violation:
    path: str
    line_number: int
    matched_term: str
    severity: str
    blocks_release: bool


def load_forbidden_terms(policy_path: Path | str) -> list[str]:
    """Load forbidden terms from a markdown bullet list."""
    path = Path(policy_path)
    terms: list[str] = []

    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped.startswith("- "):
            continue

        term = stripped[2:].strip()
        if term.startswith("`") and term.endswith("`"):
            term = term[1:-1].strip()

        if term and term not in terms:
            terms.append(term)

    return terms


def scan_forbidden_patterns(
    root: Path | str,
    terms: Sequence[str] | None = None,
    targets: Sequence[Path | str] = DEFAULT_SCAN_TARGETS,
    excluded_areas: Sequence[str] = DEFAULT_EXCLUDED_AREAS,
    policy_path: Path | str = DEFAULT_POLICY_PATH,
) -> dict:
    """Scan target directories and return a validation report."""
    root_path = Path(root).resolve()
    policy_file = _resolve_path(root_path, policy_path)
    loaded_terms = list(terms) if terms is not None else load_forbidden_terms(policy_file)

    violations: list[Violation] = []
    for file_path in _iter_target_files(root_path, targets, excluded_areas):
        violations.extend(_scan_file(root_path, file_path, loaded_terms))

    return build_validation_report(violations)


def build_validation_report(violations: Sequence[Violation]) -> dict:
    passed = not violations
    return {
        "rule_name": RULE_NAME,
        "passed": passed,
        "status": "passed" if passed else "failed",
        "violation_count": len(violations),
        "violations": [asdict(violation) for violation in violations],
    }


def _scan_file(root: Path, file_path: Path, terms: Sequence[str]) -> list[Violation]:
    violations: list[Violation] = []
    with file_path.open("r", encoding="utf-8", errors="replace") as handle:
        for line_number, line in enumerate(handle, start=1):
            for term in terms:
                if term in line:
                    violations.append(
                        Violation(
                            path=file_path.relative_to(root).as_posix(),
                            line_number=line_number,
                            matched_term=term,
                            severity=DEFAULT_SEVERITY,
                            blocks_release=True,
                        )
                    )
    return violations


def _iter_target_files(
    root: Path,
    targets: Sequence[Path | str],
    excluded_areas: Sequence[str],
) -> Iterable[Path]:
    for target in targets:
        target_path = _resolve_path(root, target)
        if not target_path.exists() or _is_excluded(root, target_path, excluded_areas):
            continue

        if target_path.is_file():
            yield target_path
            continue

        for path in sorted(target_path.rglob("*")):
            if path.is_file() and not _is_excluded(root, path, excluded_areas):
                yield path


def _resolve_path(root: Path, path: Path | str) -> Path:
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return root / candidate


def _is_excluded(root: Path, path: Path, excluded_areas: Sequence[str]) -> bool:
    try:
        relative = path.relative_to(root)
    except ValueError:
        return False

    relative_text = relative.as_posix()
    parts = set(relative.parts)
    for excluded in excluded_areas:
        if "/" in excluded:
            if relative_text == excluded or relative_text.startswith(f"{excluded}/"):
                return True
        elif excluded in parts:
            return True
    return False


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run forbidden pattern policy validation.")
    parser.add_argument("--root", default=".", help="Repository root to scan.")
    parser.add_argument(
        "--policy",
        default=str(DEFAULT_POLICY_PATH),
        help="Policy markdown file containing forbidden terms.",
    )
    parser.add_argument(
        "--target",
        action="append",
        dest="targets",
        help="Target path to scan. May be passed more than once.",
    )
    args = parser.parse_args(argv)

    report = scan_forbidden_patterns(
        root=args.root,
        targets=args.targets or DEFAULT_SCAN_TARGETS,
        policy_path=args.policy,
    )
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
