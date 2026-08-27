import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.audit_replay import (
    check_replay_consistency,
    load_audit_events,
    replay_audit,
    validate_audit_sequence,
)
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators


REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_POLICY = REPO_ROOT / "policies" / "forbidden_terms.md"


def make_root(root):
    for directory in [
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


def audit_event(object_id="audit_001", ordering=1, event="source_added"):
    return {
        "object_type": "Audit Event",
        "object_id": object_id,
        "status": "recorded",
        "audited_object": "source_001",
        "audited_object_type": "Source",
        "event": event,
        "prior_state": {"status": "not_created"},
        "resulting_state": {"status": "candidate"},
        "trigger": "test",
        "reason": "test event",
        "ordering_information": ordering,
    }


def write_json(root, relative_path, data):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def write_audit(root, file_id, data):
    return write_json(root, f"stores/audit/{file_id}.json", data)


def snapshot_store_text(root, store):
    store_dir = Path(root) / "stores" / store
    return {
        path.name: path.read_text(encoding="utf-8")
        for path in sorted(store_dir.glob("*.json"))
    }


class AuditReplayTests(unittest.TestCase):
    def test_can_load_audit_events(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_audit(temp_dir, "audit_001", audit_event())

            events = load_audit_events(temp_dir)

            self.assertEqual(1, len(events))
            self.assertEqual("audit_001", events[0]["object_id"])

    def test_audit_events_sort_by_numeric_ordering_information(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_audit(temp_dir, "audit_002", audit_event("audit_002", 2))
            write_audit(temp_dir, "audit_001", audit_event("audit_001", 1))

            events = load_audit_events(temp_dir)

            self.assertEqual(["audit_001", "audit_002"], [event["object_id"] for event in events])

    def test_audit_events_sort_by_string_ordering_information(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_audit(temp_dir, "audit_b", audit_event("audit_b", "b"))
            write_audit(temp_dir, "audit_a", audit_event("audit_a", "a"))

            events = load_audit_events(temp_dir)

            self.assertEqual(["audit_a", "audit_b"], [event["object_id"] for event in events])

    def test_missing_prior_state_fails(self):
        event = audit_event()
        event.pop("prior_state")

        report = validate_audit_sequence(".", [event])

        self.assertFalse(report["passed"])

    def test_missing_resulting_state_fails(self):
        event = audit_event()
        event.pop("resulting_state")

        report = validate_audit_sequence(".", [event])

        self.assertFalse(report["passed"])

    def test_missing_trigger_fails(self):
        event = audit_event()
        event.pop("trigger")

        report = validate_audit_sequence(".", [event])

        self.assertFalse(report["passed"])

    def test_missing_reason_fails(self):
        event = audit_event()
        event.pop("reason")

        report = validate_audit_sequence(".", [event])

        self.assertFalse(report["passed"])

    def test_missing_ordering_information_fails(self):
        event = audit_event()
        event.pop("ordering_information")

        report = validate_audit_sequence(".", [event])

        self.assertFalse(report["passed"])

    def test_object_type_other_than_audit_event_fails(self):
        event = audit_event()
        event["object_type"] = "Claim"

        report = validate_audit_sequence(".", [event])

        self.assertFalse(report["passed"])

    def test_duplicate_audit_object_id_fails_if_possible(self):
        first = audit_event("audit_duplicate", 1)
        second = audit_event("audit_duplicate", 2)

        report = validate_audit_sequence(".", [first, second])

        self.assertFalse(report["passed"])
        self.assertTrue(any(v["rule"] == "audit_event_duplicate_id" for v in report["violations"]))

    def test_replay_report_json_is_created(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_audit(temp_dir, "audit_001", audit_event())

            replay_audit(temp_dir)

            self.assertTrue((Path(temp_dir) / "views" / "audit_replay_report.json").is_file())

    def test_replay_report_markdown_is_created(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_audit(temp_dir, "audit_001", audit_event())

            replay_audit(temp_dir)

            self.assertTrue((Path(temp_dir) / "views" / "audit_replay_report.md").is_file())

    def test_replay_report_contains_audit_event_count(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_audit(temp_dir, "audit_001", audit_event())

            replay_audit(temp_dir)
            data = json.loads((Path(temp_dir) / "views" / "audit_replay_report.json").read_text())

            self.assertIn("audit_event_count", data)

    def test_replay_report_contains_replay_steps(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_audit(temp_dir, "audit_001", audit_event())

            replay_audit(temp_dir)
            data = json.loads((Path(temp_dir) / "views" / "audit_replay_report.json").read_text())

            self.assertIn("replay_steps", data)
            self.assertEqual(1, len(data["replay_steps"]))

    def test_replay_detects_claim_without_evidence_or_inference(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(temp_dir, "stores/claim/claim_001.json", {"object_type": "Claim", "object_id": "claim_001", "status": "candidate"})

            report = check_replay_consistency(temp_dir, [])

            self.assertTrue(any(v["rule"] == "claim_missing_support" for v in report["violations"]))

    def test_replay_detects_bom_item_without_supporting_claims(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(temp_dir, "stores/bom/item_001.json", {"object_type": "BOM Item", "object_id": "item_001", "status": "candidate"})

            report = check_replay_consistency(temp_dir, [])

            self.assertTrue(any(v["rule"] == "bom_item_missing_supporting_claims" for v in report["violations"]))

    def test_replay_detects_confirmed_bom_item_without_supported_claim_or_review(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(
                temp_dir,
                "stores/claim/claim_001.json",
                {
                    "object_type": "Claim",
                    "object_id": "claim_001",
                    "status": "qualified",
                    "inference_justification": {"basis": "manual"},
                    "supporting_evidence": [],
                },
            )
            write_json(
                temp_dir,
                "stores/bom/item_001.json",
                {
                    "object_type": "BOM Item",
                    "object_id": "item_001",
                    "status": "confirmed",
                    "supporting_claims": ["claim_001"],
                },
            )

            report = check_replay_consistency(temp_dir, [])

            self.assertTrue(any(v["rule"] == "confirmed_bom_item_missing_support_or_review" for v in report["violations"]))

    def test_replay_detects_material_known_without_support(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(
                temp_dir,
                "stores/bom/item_001.json",
                {
                    "object_type": "BOM Item",
                    "object_id": "item_001",
                    "status": "candidate",
                    "supporting_claims": ["claim_001"],
                    "material_field_group": {"material_status": "material_known", "material_name": "ABS"},
                },
            )

            report = check_replay_consistency(temp_dir, [])

            self.assertTrue(any(v["rule"] == "material_known_without_support" for v in report["violations"]))

    def test_replay_detects_blank_unknown(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(
                temp_dir,
                "stores/unknown_gap/unknown_001.json",
                {
                    "object_type": "Unknown Value",
                    "object_id": "unknown_001",
                    "status": "open unknown",
                    "unknown_target": "item_001",
                    "affected_field_or_relation": "material_name",
                    "unknown_reason": "",
                },
            )

            report = check_replay_consistency(temp_dir, [])

            self.assertTrue(any(v["rule"] == "unknown_value_missing_required_field" for v in report["violations"]))

    def test_replay_detects_gap_missing_impact(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(
                temp_dir,
                "stores/unknown_gap/gap_001.json",
                {
                    "object_type": "Gap Report",
                    "object_id": "gap_001",
                    "status": "open gap",
                    "gap_target": "item_001",
                    "missingness_description": "missing material",
                    "impact": "",
                },
            )

            report = check_replay_consistency(temp_dir, [])

            self.assertTrue(any(v["rule"] == "gap_report_missing_required_field" for v in report["violations"]))

    def test_replay_detects_conflict_missing_conflicting_claims(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(temp_dir, "stores/conflict/conflict_001.json", {"object_type": "Conflict", "object_id": "conflict_001", "status": "open"})

            report = check_replay_consistency(temp_dir, [])

            self.assertTrue(any(v["rule"] == "conflict_missing_conflicting_claims" for v in report["violations"]))

    def test_replay_detects_review_object_missing_reason(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(
                temp_dir,
                "stores/review/review_001.json",
                {
                    "object_type": "Human Review Decision",
                    "object_id": "review_001",
                    "status": "review_candidate",
                    "review_target": "claim_001",
                    "evidence_considered": [],
                    "state_effect": "pending",
                    "audit_requirement": "required",
                },
            )

            report = check_replay_consistency(temp_dir, [])

            self.assertTrue(any(v["rule"] == "review_missing_required_field" for v in report["violations"]))

    def test_replay_detects_lifecycle_missing_transition_reason(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(
                temp_dir,
                "stores/lifecycle/life_001.json",
                {
                    "object_type": "Candidate Lifecycle",
                    "object_id": "life_001",
                    "status": "recorded",
                    "previous_state": "candidate",
                    "resulting_state": "confirmed",
                },
            )

            report = check_replay_consistency(temp_dir, [])

            self.assertTrue(any(v["rule"] == "lifecycle_missing_transition_field" for v in report["violations"]))

    def test_replay_wraps_policy_validator_result(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            (Path(temp_dir) / "stores" / "bom" / "bad.txt").write_text("selected_process", encoding="utf-8")

            report = check_replay_consistency(temp_dir, [])

            self.assertFalse(report["policy_validator_passed"])
            self.assertTrue(any(v["rule"] == "policy_validator" for v in report["violations"]))

    def test_replay_wraps_validation_runner_result(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_json(temp_dir, "stores/claim/claim_001.json", {"object_type": "Claim", "object_id": "claim_001", "status": "candidate"})

            report = check_replay_consistency(temp_dir, [])

            self.assertFalse(report["validation_runner_passed"])
            self.assertTrue(any(v["rule"] == "validation_runner" for v in report["violations"]))

    def test_replay_run_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_audit(temp_dir, "audit_001", audit_event())

            replay_audit(temp_dir)

            events = list_audit_events(temp_dir)
            self.assertTrue(any(event["event"] == "audit_replay_run" for event in events))

    def test_replay_does_not_modify_knowledge_store_objects(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            for store in ["source", "evidence", "claim", "bom", "unknown_gap", "review", "lifecycle"]:
                write_json(
                    temp_dir,
                    f"stores/{store}/{store}_001.json",
                    {"object_type": "Source", "object_id": f"{store}_001", "status": "candidate"},
                )
            before = {store: snapshot_store_text(temp_dir, store) for store in ["source", "evidence", "claim", "bom", "unknown_gap", "review", "lifecycle"]}

            replay_audit(temp_dir)

            after = {store: snapshot_store_text(temp_dir, store) for store in ["source", "evidence", "claim", "bom", "unknown_gap", "review", "lifecycle"]}
            self.assertEqual(before, after)

    def test_replay_does_not_overwrite_existing_audit_events(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            path = write_audit(temp_dir, "audit_001", audit_event())
            before = path.read_text(encoding="utf-8")

            replay_audit(temp_dir)

            self.assertEqual(before, path.read_text(encoding="utf-8"))

    def test_policy_validator_still_passes_after_clean_replay(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_audit(temp_dir, "audit_001", audit_event())

            replay_audit(temp_dir)
            report = scan_forbidden_patterns(temp_dir, policy_path=REPO_POLICY)

            self.assertTrue(report["passed"])

    def test_validation_runner_still_passes_after_clean_replay(self):
        with TemporaryDirectory() as temp_dir:
            make_root(temp_dir)
            write_audit(temp_dir, "audit_001", audit_event())

            replay_audit(temp_dir)
            report = run_validators(temp_dir)

            self.assertTrue(report["passed"])


if __name__ == "__main__":
    unittest.main()
