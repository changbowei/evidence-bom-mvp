import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.expected_checks_runner import (
    evaluate_expected_check,
    evaluate_negative_check,
    load_expected_checks,
    load_expected_negative_checks,
    run_expected_checks,
)
from scripts.object_store import create_object
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators


REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_POLICY = REPO_ROOT / "policies" / "forbidden_terms.md"


def make_root(root):
    for directory in [
        "fixtures/test_device_001",
        "views",
        "stores/source",
        "stores/evidence",
        "stores/claim",
        "stores/bom",
        "stores/conflict",
        "stores/unknown_gap",
        "stores/review",
        "stores/lifecycle",
        "stores/audit",
    ]:
        (Path(root) / directory).mkdir(parents=True, exist_ok=True)


def write_fixture(root, expected, negative=""):
    fixture = Path(root) / "fixtures" / "test_device_001"
    fixture.mkdir(parents=True, exist_ok=True)
    (fixture / "expected_checks.md").write_text(expected, encoding="utf-8")
    if negative is not None:
        (fixture / "expected_negative_checks.md").write_text(negative, encoding="utf-8")


def write_clean_fixture(root):
    write_fixture(
        root,
        "\n".join(
            [
                "# Expected Checks",
                "- require_file: views/example.md",
                "- require_text: views/example.md | source_of_truth: false",
                "- require_validation_passed:",
                "- require_policy_passed:",
            ]
        ),
        "\n".join(
            [
                "# Expected Negative Checks",
                "- forbid_view_source_of_truth: views/example.md",
                "- forbid_anywhere_in_scanned_outputs: selected_process",
            ]
        ),
    )
    (Path(root) / "views" / "example.md").write_text(
        "generated_view: true\nsource_of_truth: false\n",
        encoding="utf-8",
    )


def write_json(root, relative_path, data):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def snapshot_non_audit_objects(root):
    snapshot = {}
    for store in ["source", "evidence", "claim", "bom", "unknown_gap", "review", "lifecycle"]:
        store_dir = Path(root) / "stores" / store
        snapshot[store] = {
            path.name: path.read_text(encoding="utf-8")
            for path in sorted(store_dir.glob("*.json"))
        }
    return snapshot


class ExpectedChecksRunnerTests(unittest.TestCase):
    def test_can_load_expected_checks(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_fixture(temp_dir, "- require_file: views/example.md\n")

            checks = load_expected_checks(temp_dir, "test_device_001")

            self.assertEqual(1, len(checks))
            self.assertEqual("require_file", checks[0]["op"])

    def test_missing_expected_negative_checks_is_allowed(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            fixture = Path(temp_dir) / "fixtures" / "test_device_001"
            (fixture / "expected_checks.md").write_text("- require_file: views/example.md\n", encoding="utf-8")

            self.assertEqual([], load_expected_negative_checks(temp_dir, "test_device_001"))

    def test_require_file_passes(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            (Path(temp_dir) / "views" / "example.md").write_text("ok", encoding="utf-8")

            result = evaluate_expected_check(temp_dir, "require_file: views/example.md")

            self.assertTrue(result["passed"])

    def test_require_file_fails_when_missing(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)

            result = evaluate_expected_check(temp_dir, "require_file: views/missing.md")

            self.assertFalse(result["passed"])

    def test_require_text_passes(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            (Path(temp_dir) / "views" / "example.md").write_text("battery pack", encoding="utf-8")

            result = evaluate_expected_check(temp_dir, "require_text: views/example.md | battery pack")

            self.assertTrue(result["passed"])

    def test_require_text_fails_when_missing(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            (Path(temp_dir) / "views" / "example.md").write_text("battery", encoding="utf-8")

            result = evaluate_expected_check(temp_dir, "require_text: views/example.md | motor")

            self.assertFalse(result["passed"])

    def test_require_object_type_passes(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(temp_dir, "stores/bom/item_001.json", {"object_type": "BOM Item", "status": "candidate"})

            result = evaluate_expected_check(temp_dir, "require_object_type: stores/bom/item_001.json | BOM Item")

            self.assertTrue(result["passed"])

    def test_require_object_type_fails_when_wrong(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(temp_dir, "stores/bom/item_001.json", {"object_type": "Claim", "status": "candidate"})

            result = evaluate_expected_check(temp_dir, "require_object_type: stores/bom/item_001.json | BOM Item")

            self.assertFalse(result["passed"])

    def test_require_status_passes(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(temp_dir, "stores/bom/item_001.json", {"object_type": "BOM Item", "status": "candidate"})

            result = evaluate_expected_check(temp_dir, "require_status: stores/bom/item_001.json | candidate")

            self.assertTrue(result["passed"])

    def test_require_material_unknown_passes_for_material_unknown(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(
                temp_dir,
                "stores/bom/item_001.json",
                {
                    "object_type": "BOM Item",
                    "status": "candidate",
                    "material_unknown": {"unknown_reason": "not found"},
                },
            )

            result = evaluate_expected_check(temp_dir, "require_material_unknown: stores/bom/item_001.json")

            self.assertTrue(result["passed"])

    def test_require_unknown_reason_passes(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(
                temp_dir,
                "stores/unknown_gap/unknown_001.json",
                {"object_type": "Unknown Value", "status": "open unknown", "unknown_reason": "not found"},
            )

            result = evaluate_expected_check(
                temp_dir,
                "require_unknown_reason: stores/unknown_gap/unknown_001.json | not found",
            )

            self.assertTrue(result["passed"])

    def test_require_gap_passes_for_gap_report(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(
                temp_dir,
                "stores/unknown_gap/gap_001.json",
                {"object_type": "Gap Report", "status": "open gap"},
            )

            result = evaluate_expected_check(temp_dir, "require_gap: stores/unknown_gap/gap_001.json")

            self.assertTrue(result["passed"])

    def test_require_validation_passed_works(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)

            result = evaluate_expected_check(temp_dir, "require_validation_passed:")

            self.assertTrue(result["passed"])

    def test_require_policy_passed_works(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)

            result = evaluate_expected_check(temp_dir, "require_policy_passed:")

            self.assertTrue(result["passed"])

    def test_forbid_text_fails_when_text_exists(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            (Path(temp_dir) / "views" / "example.md").write_text("bad text", encoding="utf-8")

            result = evaluate_negative_check(temp_dir, "forbid_text: views/example.md | bad text")

            self.assertFalse(result["passed"])

    def test_forbid_object_key_fails_when_key_exists(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(
                temp_dir,
                "stores/bom/item_001.json",
                {"object_type": "BOM Item", "nested": {"selected_process": "bad"}},
            )

            result = evaluate_negative_check(
                temp_dir,
                "forbid_object_key: stores/bom/item_001.json | selected_process",
            )

            self.assertFalse(result["passed"])

    def test_forbid_blank_unknown_fails_on_blank_unknown(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(
                temp_dir,
                "stores/unknown_gap/unknown_001.json",
                {
                    "object_type": "Unknown Value",
                    "status": "open unknown",
                    "unknown_target": "item_001",
                    "affected_field_or_relation": "material_name",
                    "unknown_reason": "",
                },
            )

            result = evaluate_negative_check(temp_dir, "forbid_blank_unknown: stores/unknown_gap/unknown_001.json")

            self.assertFalse(result["passed"])

    def test_forbid_view_source_of_truth_fails_on_true_metadata(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            (Path(temp_dir) / "views" / "example.md").write_text("source_of_truth: true", encoding="utf-8")

            result = evaluate_negative_check(temp_dir, "forbid_view_source_of_truth: views/example.md")

            self.assertFalse(result["passed"])

    def test_forbid_anywhere_in_scanned_outputs_catches_selected_process(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            (Path(temp_dir) / "stores" / "bom" / "bad.txt").write_text("selected_process", encoding="utf-8")

            result = evaluate_negative_check(temp_dir, "forbid_anywhere_in_scanned_outputs: selected_process")

            self.assertFalse(result["passed"])

    def test_expected_check_report_json_is_created(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_clean_fixture(temp_dir)

            run_expected_checks(temp_dir)

            self.assertTrue((Path(temp_dir) / "views" / "expected_checks_report.json").is_file())

    def test_expected_check_report_markdown_is_created(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_clean_fixture(temp_dir)

            run_expected_checks(temp_dir)

            self.assertTrue((Path(temp_dir) / "views" / "expected_checks_report.md").is_file())

    def test_expected_check_run_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_clean_fixture(temp_dir)

            run_expected_checks(temp_dir)

            events = list_audit_events(temp_dir)
            self.assertTrue(any(event["event"] == "expected_checks_run" for event in events))

    def test_runner_does_not_modify_knowledge_objects(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_clean_fixture(temp_dir)
            create_object(temp_dir, "source", "source_001", {"object_type": "Source", "object_id": "source_001", "status": "candidate"})
            create_object(temp_dir, "evidence", "evidence_001", {"object_type": "Evidence", "object_id": "evidence_001", "status": "candidate"})
            create_object(
                temp_dir,
                "claim",
                "claim_001",
                {
                    "object_type": "Claim",
                    "object_id": "claim_001",
                    "status": "candidate",
                    "supporting_evidence": ["evidence_001"],
                },
            )
            create_object(
                temp_dir,
                "bom",
                "item_001",
                {
                    "object_type": "BOM Item",
                    "object_id": "item_001",
                    "status": "candidate",
                    "supporting_claims": ["claim_001"],
                    "material_unknown": {"unknown_reason": "not found"},
                },
            )
            create_object(
                temp_dir,
                "unknown_gap",
                "unknown_001",
                {
                    "object_type": "Unknown Value",
                    "object_id": "unknown_001",
                    "status": "open unknown",
                    "unknown_target": "item_001",
                    "affected_field_or_relation": "material_name",
                    "unknown_reason": "not found",
                },
            )
            create_object(temp_dir, "review", "review_001", {"object_type": "Human Review Decision", "object_id": "review_001", "status": "review_candidate"})
            create_object(temp_dir, "lifecycle", "life_001", {"object_type": "Candidate Lifecycle", "object_id": "life_001", "status": "candidate"})
            before = snapshot_non_audit_objects(temp_dir)

            run_expected_checks(temp_dir)

            self.assertEqual(before, snapshot_non_audit_objects(temp_dir))

    def test_policy_validator_still_passes_after_clean_expected_checks(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_clean_fixture(temp_dir)

            run_expected_checks(temp_dir)
            report = scan_forbidden_patterns(temp_dir, policy_path=REPO_POLICY)

            self.assertTrue(report["passed"])

    def test_validation_runner_still_passes_after_clean_expected_checks(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_clean_fixture(temp_dir)

            run_expected_checks(temp_dir)
            report = run_validators(temp_dir)

            self.assertTrue(report["passed"])


if __name__ == "__main__":
    unittest.main()
