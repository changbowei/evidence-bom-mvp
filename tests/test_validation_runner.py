import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.validation_runner import (
    run_validators,
    validate_audit_events_valid,
    validate_bom_table_generated_view_only,
    validate_conflicts_preserve_claims,
    validate_forbidden_patterns,
    validate_material_field_group_required,
    validate_material_known_has_support,
    validate_no_bom_item_without_supporting_claim,
    validate_no_claim_without_evidence,
    validate_no_confirmed_item_without_evidence_or_review,
    validate_no_evidence_direct_to_bom_item,
    validate_no_global_scores,
    validate_unknown_values_not_empty,
)


def write_store_object(root, store_name, object_id, data):
    path = Path(root) / "stores" / store_name / f"{object_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def claim(object_id="claim_001", **extra):
    data = {
        "object_type": "Claim",
        "object_id": object_id,
        "status": "candidate",
    }
    data.update(extra)
    return data


def bom_item(object_id="bom_item_001", status="candidate", **extra):
    data = {
        "object_type": "BOM Item",
        "object_id": object_id,
        "status": status,
    }
    data.update(extra)
    return data


def conflict(object_id="conflict_001", **extra):
    data = {
        "object_type": "Conflict",
        "object_id": object_id,
        "status": "open",
    }
    data.update(extra)
    return data


def audit_event(object_id="audit_001", **extra):
    data = {
        "object_type": "Audit Event",
        "object_id": object_id,
        "status": "recorded",
        "audited_object": "source_001",
        "audited_object_type": "Source",
        "event": "created",
        "prior_state": {"status": "missing"},
        "resulting_state": {"status": "candidate"},
        "trigger": "unit test",
        "reason": "validate audit guardrail",
        "ordering_information": 1,
    }
    data.update(extra)
    return data


class ValidationRunnerTests(unittest.TestCase):
    def test_empty_stores_pass(self):
        with TemporaryDirectory() as temp_dir:
            report = run_validators(temp_dir)

        self.assertTrue(report["passed"])
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["violation_count"], 0)

    def test_validation_runner_returns_required_report_fields(self):
        with TemporaryDirectory() as temp_dir:
            report = run_validators(temp_dir)

        for field in [
            "status",
            "passed",
            "rule_count",
            "violation_count",
            "rule_reports",
        ]:
            self.assertIn(field, report)
        self.assertGreaterEqual(report["rule_count"], 6)
        for rule_report in report["rule_reports"]:
            for field in [
                "rule_name",
                "passed",
                "status",
                "severity",
                "blocks_release",
                "violation_count",
                "violations",
            ]:
                self.assertIn(field, rule_report)

    def test_claim_without_support_fails(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(temp_dir, "claim", "claim_001", claim())

            report = validate_no_claim_without_evidence(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)
        violation = report["violations"][0]
        self.assertEqual(violation["path"], "stores/claim/claim_001.json")
        self.assertEqual(violation["object_id"], "claim_001")
        self.assertEqual(violation["object_type"], "Claim")
        self.assertIn("message", violation)
        self.assertIn("suggested_repair", violation)

    def test_claim_with_supporting_evidence_passes(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "claim",
                "claim_001",
                claim(supporting_evidence=["evidence_001"]),
            )

            report = validate_no_claim_without_evidence(temp_dir)

        self.assertTrue(report["passed"])

    def test_bom_item_with_direct_evidence_shortcut_fails(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "bom",
                "bom_item_001",
                bom_item(
                    supporting_claims=["claim_001"],
                    material_unknown={"unknown_reason": "not found"},
                    evidence_refs=["evidence_001"],
                ),
            )

            report = validate_no_evidence_direct_to_bom_item(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)

    def test_bom_item_without_supporting_claims_fails(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "bom",
                "bom_item_001",
                bom_item(material_unknown={"unknown_reason": "not found"}),
            )

            report = validate_no_bom_item_without_supporting_claim(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)

    def test_confirmed_bom_item_without_claim_support_or_review_fails(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "bom",
                "bom_item_001",
                bom_item(
                    status="confirmed",
                    supporting_claims=["claim_001"],
                    material_unknown={"unknown_reason": "not found"},
                ),
            )
            write_store_object(temp_dir, "claim", "claim_001", claim())

            report = validate_no_confirmed_item_without_evidence_or_review(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)

    def test_confirmed_bom_item_with_review_reference_passes(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "bom",
                "bom_item_001",
                bom_item(
                    status="confirmed",
                    supporting_claims=["claim_001"],
                    material_unknown={"unknown_reason": "not found"},
                    human_review_decision="review_001",
                ),
            )

            report = validate_no_confirmed_item_without_evidence_or_review(temp_dir)

        self.assertTrue(report["passed"])

    def test_bom_item_missing_material_group_or_unknown_fails(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "bom",
                "bom_item_001",
                bom_item(supporting_claims=["claim_001"]),
            )

            report = validate_material_field_group_required(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)

    def test_bom_item_with_material_unknown_passes(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "bom",
                "bom_item_001",
                bom_item(
                    supporting_claims=["claim_001"],
                    material_unknown={"unknown_reason": "source insufficient"},
                ),
            )

            report = validate_material_field_group_required(temp_dir)

        self.assertTrue(report["passed"])

    def test_policy_validator_wrapper_catches_forbidden_term_in_store_object(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "bom",
                "bom_item_001",
                {
                    "object_type": "BOM Item",
                    "object_id": "bom_item_001",
                    "status": "candidate",
                    "supporting_claims": ["claim_001"],
                    "material_unknown": {"unknown_reason": "not found"},
                    "selected_process": "casting",
                },
            )

            report = validate_forbidden_patterns(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)
        violation = report["violations"][0]
        self.assertEqual(violation["path"], "stores/bom/bom_item_001.json")
        self.assertEqual(violation["matched_term"], "selected_process")

    def test_no_blank_unknown_catches_blank_unknown_reason(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "unknown_gap",
                "unknown_001",
                {
                    "object_type": "Unknown Value",
                    "object_id": "unknown_001",
                    "status": "open",
                    "unknown_target": "bom_item_001",
                    "unknown_reason": " ",
                },
            )

            report = validate_unknown_values_not_empty(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)

    def test_no_blank_unknown_catches_blank_material_unknown_in_bom_item(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "bom",
                "bom_item_001",
                bom_item(
                    supporting_claims=["claim_001"],
                    material_unknown="",
                ),
            )

            report = validate_unknown_values_not_empty(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)

    def test_material_known_without_support_fails(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "bom",
                "bom_item_001",
                bom_item(
                    supporting_claims=["claim_001"],
                    material_field_group={"material_name": "ABS"},
                ),
            )

            report = validate_material_known_has_support(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)

    def test_material_known_with_material_claim_passes(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "bom",
                "bom_item_001",
                bom_item(
                    supporting_claims=["claim_001"],
                    material_field_group={"material_name": "ABS"},
                    material_claim="claim_001",
                ),
            )

            report = validate_material_known_has_support(temp_dir)

        self.assertTrue(report["passed"])

    def test_explicit_material_unknown_passes_material_support_validator(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "bom",
                "bom_item_001",
                bom_item(
                    supporting_claims=["claim_001"],
                    material_field_group={"material_name": "Unknown"},
                    material_unknown={"unknown_reason": "source insufficient"},
                ),
            )

            report = validate_material_known_has_support(temp_dir)

        self.assertTrue(report["passed"])

    def test_reliability_score_key_in_store_object_fails(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "source",
                "source_001",
                {
                    "object_type": "Source",
                    "object_id": "source_001",
                    "status": "candidate",
                    "reliability_score": 1,
                },
            )

            report = validate_no_global_scores(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)
        self.assertEqual(report["violations"][0]["matched_key"], "reliability_score")

    def test_conflict_without_conflicting_claims_fails(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(temp_dir, "conflict", "conflict_001", conflict())

            report = validate_conflicts_preserve_claims(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)

    def test_conflict_with_preferred_claim_but_no_resolution_rationale_fails(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "conflict",
                "conflict_001",
                conflict(
                    conflicting_claims=["claim_001", "claim_002"],
                    preferred_claim="claim_001",
                ),
            )

            report = validate_conflicts_preserve_claims(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)

    def test_conflict_with_deleted_claims_fails(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "conflict",
                "conflict_001",
                conflict(
                    conflicting_claims=["claim_001", "claim_002"],
                    deleted_claims=["claim_002"],
                ),
            )

            report = validate_conflicts_preserve_claims(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)

    def test_valid_conflict_with_conflicting_claims_passes(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "conflict",
                "conflict_001",
                conflict(conflicting_claims=["claim_001", "claim_002"]),
            )

            report = validate_conflicts_preserve_claims(temp_dir)

        self.assertTrue(report["passed"])

    def test_invalid_audit_event_missing_prior_state_fails(self):
        self.assert_invalid_audit_event_field_fails("prior_state")

    def test_invalid_audit_event_missing_resulting_state_fails(self):
        self.assert_invalid_audit_event_field_fails("resulting_state")

    def test_invalid_audit_event_missing_ordering_information_fails(self):
        self.assert_invalid_audit_event_field_fails("ordering_information")

    def test_view_with_source_of_truth_true_fails(self):
        with TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "views" / "bom_view.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("source_of_truth: true\n", encoding="utf-8")

            report = validate_bom_table_generated_view_only(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)

    def test_stores_bom_object_type_bom_table_fails(self):
        with TemporaryDirectory() as temp_dir:
            write_store_object(
                temp_dir,
                "bom",
                "bom_table_001",
                {
                    "object_type": "BOM Table",
                    "object_id": "bom_table_001",
                    "status": "generated",
                },
            )

            report = validate_bom_table_generated_view_only(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)

    def assert_invalid_audit_event_field_fails(self, field):
        with TemporaryDirectory() as temp_dir:
            data = audit_event()
            data.pop(field)
            write_store_object(temp_dir, "audit", "audit_001", data)

            report = validate_audit_events_valid(temp_dir)

        self.assertFalse(report["passed"])
        self.assertEqual(report["violation_count"], 1)


if __name__ == "__main__":
    unittest.main()
