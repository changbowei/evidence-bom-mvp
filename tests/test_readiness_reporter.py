import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.policy_validator import scan_forbidden_patterns
from scripts.readiness_reporter import (
    REQUIRED_VIEW_FILES,
    collect_audit_replay_status,
    collect_expected_checks_status,
    collect_policy_status,
    collect_validation_status,
    collect_view_status,
    generate_readiness_report,
)
from scripts.validation_runner import run_validators


REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_POLICY = REPO_ROOT / "policies" / "forbidden_terms.md"


def make_root(root):
    for directory in [
        "views",
        "fixtures/test_device_001",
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


def write_required_views(root):
    for filename in REQUIRED_VIEW_FILES:
        (Path(root) / "views" / filename).write_text(
            "\n".join(
                [
                    f"# {filename}",
                    "",
                    "generated_view: true",
                    "source_of_truth: false",
                    "generated_from: stores",
                    "do_not_edit_as_truth: true",
                    "",
                ]
            ),
            encoding="utf-8",
        )


def write_expected_report(root, passed=True):
    data = {
        "fixture_id": "test_device_001",
        "status": "passed" if passed else "failed",
        "passed": passed,
        "expected_check_count": 1,
        "negative_check_count": 1,
        "failure_count": 0 if passed else 1,
        "failures": [],
        "warnings": [],
        "limitations": ["Expected checks are partial fixture checks."],
    }
    (Path(root) / "views" / "expected_checks_report.json").write_text(json.dumps(data), encoding="utf-8")


def write_replay_report(root, passed=True):
    data = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "audit_event_count": 1,
        "reconstructed_object_count": 1,
        "replay_steps": [],
        "violations": [] if passed else [{"rule": "test", "blocks_readiness": True}],
        "warnings": [],
        "limitations": ["Replay reports are not readiness decisions."],
        "policy_validator_passed": True,
        "validation_runner_passed": True,
    }
    (Path(root) / "views" / "audit_replay_report.json").write_text(json.dumps(data), encoding="utf-8")


def write_clean_inputs(root):
    make_root(root)
    write_required_views(root)
    write_expected_report(root, True)
    write_replay_report(root, True)


def write_json(root, relative_path, data):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def snapshot_store_text(root, store):
    store_dir = Path(root) / "stores" / store
    return {
        path.name: path.read_text(encoding="utf-8")
        for path in sorted(store_dir.glob("*.json"))
    }


class ReadinessReporterTests(unittest.TestCase):
    def test_can_generate_readiness_report(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)

            report = generate_readiness_report(temp_dir)

            self.assertIn(report["status"], {"ready", "ready_with_limitations", "blocked"})

    def test_readiness_report_json_is_created(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)

            generate_readiness_report(temp_dir)

            self.assertTrue((Path(temp_dir) / "views" / "readiness_report.json").is_file())

    def test_readiness_report_markdown_is_created(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)

            generate_readiness_report(temp_dir)

            self.assertTrue((Path(temp_dir) / "views" / "readiness_report.md").is_file())

    def test_report_contains_status(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)

            report = generate_readiness_report(temp_dir)

            self.assertIn("status", report)

    def test_report_contains_release_gates(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)

            report = generate_readiness_report(temp_dir)

            self.assertIn("release_gates", report)

    def test_report_contains_downstream_handoff_gates(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)

            report = generate_readiness_report(temp_dir)

            self.assertIn("downstream_handoff_gates", report)

    def test_missing_expected_checks_report_blocks_readiness(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)
            (Path(temp_dir) / "views" / "expected_checks_report.json").unlink()

            report = generate_readiness_report(temp_dir)

            self.assertEqual("blocked", report["status"])
            self.assertFalse(collect_expected_checks_status(temp_dir)["passed"])

    def test_failed_expected_checks_block_readiness(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)
            write_expected_report(temp_dir, False)

            report = generate_readiness_report(temp_dir)

            self.assertEqual("blocked", report["status"])

    def test_missing_audit_replay_report_blocks_readiness(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)
            (Path(temp_dir) / "views" / "audit_replay_report.json").unlink()

            report = generate_readiness_report(temp_dir)

            self.assertEqual("blocked", report["status"])
            self.assertFalse(collect_audit_replay_status(temp_dir)["passed"])

    def test_failed_audit_replay_blocks_readiness(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)
            write_replay_report(temp_dir, False)

            report = generate_readiness_report(temp_dir)

            self.assertEqual("blocked", report["status"])

    def test_missing_required_view_blocks_readiness(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)
            (Path(temp_dir) / "views" / "source_view.md").unlink()

            report = generate_readiness_report(temp_dir)

            self.assertEqual("blocked", report["status"])
            self.assertFalse(collect_view_status(temp_dir)["passed"])

    def test_view_with_source_of_truth_true_blocks_readiness(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)
            (Path(temp_dir) / "views" / "evidence_bom_view.md").write_text(
                "generated_view: true\nsource_of_truth: true\ndo_not_edit_as_truth: true\n",
                encoding="utf-8",
            )

            report = generate_readiness_report(temp_dir)

            self.assertEqual("blocked", report["status"])

    def test_validation_runner_failure_blocks_readiness(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)
            write_json(temp_dir, "stores/claim/claim_001.json", {"object_type": "Claim", "object_id": "claim_001", "status": "candidate"})

            report = generate_readiness_report(temp_dir)

            self.assertEqual("blocked", report["status"])
            self.assertFalse(collect_validation_status(temp_dir)["passed"])

    def test_policy_validator_failure_blocks_readiness(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)
            (Path(temp_dir) / "stores" / "bom" / "bad.txt").write_text("selected_process", encoding="utf-8")

            report = generate_readiness_report(temp_dir)

            self.assertEqual("blocked", report["status"])
            self.assertFalse(collect_policy_status(temp_dir)["passed"])

    def test_unknown_value_produces_ready_with_limitations_without_blockers(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)
            write_json(
                temp_dir,
                "stores/unknown_gap/unknown_001.json",
                {
                    "object_type": "Unknown Value",
                    "object_id": "unknown_001",
                    "status": "open unknown",
                    "unknown_target": "item_001",
                    "affected_field_or_relation": "material_name",
                    "unknown_reason": "not found",
                },
            )

            report = generate_readiness_report(temp_dir)

            self.assertEqual("ready_with_limitations", report["status"])

    def test_gap_report_produces_ready_with_limitations_without_blockers(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)
            write_json(
                temp_dir,
                "stores/unknown_gap/gap_001.json",
                {
                    "object_type": "Gap Report",
                    "object_id": "gap_001",
                    "status": "open gap",
                    "gap_target": "item_001",
                    "gap_type": "missing_material",
                    "missingness_description": "Material not found",
                    "impact": "Limits downstream use",
                },
            )

            report = generate_readiness_report(temp_dir)

            self.assertEqual("ready_with_limitations", report["status"])

    def test_material_unknown_produces_ready_with_limitations_without_blockers(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)
            write_json(
                temp_dir,
                "stores/evidence/evidence_001.json",
                {"object_type": "Evidence", "object_id": "evidence_001", "status": "candidate"},
            )
            write_json(
                temp_dir,
                "stores/claim/claim_001.json",
                {
                    "object_type": "Claim",
                    "object_id": "claim_001",
                    "status": "qualified",
                    "supporting_evidence": ["evidence_001"],
                },
            )
            write_json(
                temp_dir,
                "stores/bom/item_001.json",
                {
                    "object_type": "BOM Item",
                    "object_id": "item_001",
                    "status": "candidate",
                    "supporting_claims": ["claim_001"],
                    "material_unknown": {"unknown_target": "material field group", "unknown_reason": "not found", "status": "open unknown"},
                },
            )

            report = generate_readiness_report(temp_dir)

            self.assertEqual("ready_with_limitations", report["status"])

    def test_no_bom_items_yet_produces_ready_with_limitations(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)

            report = generate_readiness_report(temp_dir)

            self.assertEqual("ready_with_limitations", report["status"])

    def test_readiness_report_generation_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)

            generate_readiness_report(temp_dir)

            events = list_audit_events(temp_dir)
            self.assertTrue(any(event["event"] == "readiness_report_generated" for event in events))

    def test_readiness_reporter_does_not_modify_knowledge_store_objects(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)
            for store in ["source", "evidence", "claim", "bom", "unknown_gap", "review", "lifecycle"]:
                write_json(
                    temp_dir,
                    f"stores/{store}/{store}_001.json",
                    {"object_type": "Source", "object_id": f"{store}_001", "status": "candidate"},
                )
            before = {store: snapshot_store_text(temp_dir, store) for store in ["source", "evidence", "claim", "bom", "unknown_gap", "review", "lifecycle"]}

            generate_readiness_report(temp_dir)

            after = {store: snapshot_store_text(temp_dir, store) for store in ["source", "evidence", "claim", "bom", "unknown_gap", "review", "lifecycle"]}
            self.assertEqual(before, after)

    def test_readiness_report_avoids_forbidden_policy_terms_in_clean_report(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)

            generate_readiness_report(temp_dir)
            text = (Path(temp_dir) / "views" / "readiness_report.json").read_text(encoding="utf-8")

            for term in ["selected_process", "recommended_process", "manufacturing_feasibility", "reliability_score"]:
                self.assertNotIn(term, text)

    def test_policy_validator_still_passes_after_clean_readiness_report(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)

            generate_readiness_report(temp_dir)
            report = scan_forbidden_patterns(temp_dir, policy_path=REPO_POLICY)

            self.assertTrue(report["passed"])

    def test_validation_runner_still_passes_after_clean_readiness_report(self):
        with TemporaryDirectory() as temp_dir:
            write_clean_inputs(temp_dir)

            generate_readiness_report(temp_dir)
            report = run_validators(temp_dir)

            self.assertTrue(report["passed"])


if __name__ == "__main__":
    unittest.main()
