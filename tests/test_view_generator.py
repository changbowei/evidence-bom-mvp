from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from scripts.audit_recorder import list_audit_events
from scripts.bom_integrator import integrate_bom_item, read_bom_item
from scripts.claim_creator import create_claim, update_claim_status
from scripts.evidence_creator import create_evidence
from scripts.object_store import create_object
from scripts.policy_validator import scan_forbidden_patterns
from scripts.review_manager import create_review_candidate
from scripts.source_registry import add_source, qualify_source
from scripts.text_extractor import extract_text
from scripts.unknown_gap_generator import create_gap_report, create_unknown_value
from scripts.validation_runner import run_validators
from scripts.view_generator import (
    VIEW_FILES,
    generate_views,
    list_generated_views,
)


def create_evidence_fixture(root):
    raw = Path(root) / "raw_source.txt"
    raw.write_text("battery pack listed in source", encoding="utf-8")
    add_source(
        root=root,
        source_id="source_001",
        file_path=raw,
        source_type="manual",
        target_device_context="test device",
    )
    qualify_source(root, "source_001", "qualified", "Matches target device")
    artifact = extract_text(root, "source_001")
    return create_evidence(
        root=root,
        evidence_id="evidence_001",
        artifact_id=artifact["artifact_id"],
        source_location="line 1",
        content="battery pack listed in source",
        directness="direct",
        quality="clear",
    )


def create_full_view_fixture(root):
    create_evidence_fixture(root)
    create_claim(
        root=root,
        claim_id="claim_001",
        evidence_ids=["evidence_001"],
        claim_statement="The target device includes a battery pack.",
        claim_type="item_existence",
        target_object="target_device",
        target_field_or_relation="item_existence",
        claim_value="battery pack",
    )
    update_claim_status(root, "claim_001", "qualified", "Evidence is direct")
    create_claim(
        root=root,
        claim_id="claim_process_note",
        evidence_ids=["evidence_001"],
        claim_statement="The source explicitly states a process-related observation.",
        claim_type="source-explicit process-related",
        target_object="target_device",
        target_field_or_relation="source_explicit_process_observation",
        claim_value="process-related observation",
    )
    integrate_bom_item(
        root=root,
        bom_item_id="item_001",
        claim_ids=["claim_001"],
        item_name="battery pack",
        item_role="core_component",
        structural_type="Component",
    )
    create_unknown_value(
        root,
        "unknown_001",
        "item_001",
        "material_name",
        "not found",
        related_objects=[{"object_type": "BOM Item", "object_id": "item_001"}],
    )
    create_gap_report(
        root,
        "gap_001",
        "item_001",
        "missing_material",
        "Material not found in Sources",
        "Blocks downstream analysis",
        related_objects=[{"object_type": "Unknown Value", "object_id": "unknown_001"}],
        related_unknown="unknown_001",
    )
    create_object(
        root,
        "conflict",
        "conflict_001",
        {
            "object_type": "Conflict",
            "object_id": "conflict_001",
            "status": "open",
            "conflicting_claims": ["claim_001", "claim_process_note"],
            "preferred_claim": "claim_001",
            "resolution_rationale": "Claim 001 is better aligned to the item.",
            "remaining_uncertainty": "Process-related note remains separate.",
        },
    )
    item = read_bom_item(root, "item_001")
    item["unknown_values"] = ["unknown_001"]
    item["gap_links"] = ["gap_001"]
    item["conflict_links"] = ["conflict_001"]
    create_object(root, "bom", "item_001", item)
    create_review_candidate(
        root,
        "review_001",
        "item_001",
        "BOM Item",
        "BOM Item needs review",
        "accept",
        evidence_context=["evidence_001"],
    )


def read_view(root, name):
    return (Path(root) / "views" / name).read_text(encoding="utf-8")


def snapshot_non_audit_stores(root):
    stores = [
        "source",
        "evidence",
        "claim",
        "bom",
        "conflict",
        "unknown_gap",
        "review",
        "lifecycle",
    ]
    snapshot = {}
    for store in stores:
        store_dir = Path(root) / "stores" / store
        if not store_dir.exists():
            snapshot[store] = {}
            continue
        snapshot[store] = {
            path.name: json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(store_dir.glob("*.json"))
        }
    return snapshot


class ViewGeneratorTests(unittest.TestCase):
    def test_generate_views_creates_all_required_view_files(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)

            self.assertEqual(sorted(VIEW_FILES.values()), list_generated_views(temp_dir))

    def test_each_view_contains_generated_metadata(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)

            for file_name in VIEW_FILES.values():
                text = read_view(temp_dir, file_name)
                self.assertIn("generated_view: true", text)
                self.assertIn("source_of_truth: false", text)
                self.assertIn("do_not_edit_as_truth: true", text)

    def test_evidence_bom_view_includes_supporting_claims(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            text = read_view(temp_dir, "evidence_bom_view.md")

        self.assertIn("supporting Claims", text)
        self.assertIn("claim_001", text)

    def test_evidence_bom_view_includes_unknown_gap_conflict_visibility(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            text = read_view(temp_dir, "evidence_bom_view.md")

        self.assertIn("Unknowns, Conflicts, Gaps", text)
        self.assertIn("unknown", text)
        self.assertIn("gap_001", text)
        self.assertIn("conflict_001", text)

    def test_source_view_states_source_is_not_evidence(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            text = read_view(temp_dir, "source_view.md")

        self.assertIn("Source is not Evidence.", text)

    def test_evidence_view_states_evidence_does_not_directly_support_bom_item(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            text = read_view(temp_dir, "evidence_view.md")

        self.assertIn("Evidence does not directly support BOM Items.", text)

    def test_claim_view_states_claim_is_not_bom_item(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            text = read_view(temp_dir, "claim_view.md")

        self.assertIn("Claim is not BOM Item.", text)

    def test_bom_item_view_shows_material_unknown_or_material_field_group(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            text = read_view(temp_dir, "bom_item_view.md")

        self.assertIn("material_field_group", text)
        self.assertIn("material_unknown", text)

    def test_material_view_does_not_include_selected_process(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            text = read_view(temp_dir, "material_view.md")

        self.assertNotIn("selected_process", text)

    def test_unknown_gap_view_shows_unknown_values_and_gap_reports_separately(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            text = read_view(temp_dir, "unknown_gap_view.md")

        self.assertIn("## Unknown Values", text)
        self.assertIn("## Gap Reports", text)
        self.assertIn("unknown_001", text)
        self.assertIn("gap_001", text)

    def test_conflict_view_preserves_conflicting_claims(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            text = read_view(temp_dir, "conflict_view.md")

        self.assertIn("Conflicting Claims", text)
        self.assertIn("claim_001", text)
        self.assertIn("claim_process_note", text)

    def test_review_view_shows_structured_review_fields(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            text = read_view(temp_dir, "review_view.md")

        self.assertIn("review target", text)
        self.assertIn("evidence considered", text)
        self.assertIn("state effect", text)
        self.assertIn("audit requirement", text)

    def test_audit_view_shows_prior_state_and_resulting_state(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            text = read_view(temp_dir, "audit_view.md")

        self.assertIn("prior_state", text)
        self.assertIn("resulting_state", text)

    def test_downstream_handoff_view_does_not_include_selected_process(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            text = read_view(temp_dir, "downstream_handoff_view.md")

        self.assertNotIn("selected_process", text)

    def test_downstream_handoff_view_does_not_include_manufacturing_feasibility(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            text = read_view(temp_dir, "downstream_handoff_view.md")

        self.assertNotIn("manufacturing_feasibility", text)

    def test_view_generation_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            events = list_audit_events(temp_dir)

        self.assertEqual(events[-1]["event"], "view_generated")
        self.assertEqual(events[-1]["audited_object_type"], "Generated View")

    def test_view_generation_does_not_modify_store_objects_except_audit(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            before = snapshot_non_audit_stores(temp_dir)
            generate_views(temp_dir)
            after = snapshot_non_audit_stores(temp_dir)

        self.assertEqual(before, after)

    def test_view_generation_does_not_create_bom_table_source_of_truth(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            text = "\n".join(
                path.read_text(encoding="utf-8")
                for path in sorted((Path(temp_dir) / "views").glob("*.md"))
            )

        self.assertNotIn("source_of_truth: true", text)

    def test_policy_validator_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            report = scan_forbidden_patterns(
                temp_dir,
                policy_path=Path(__file__).resolve().parents[1]
                / "policies"
                / "forbidden_terms.md",
            )

        self.assertTrue(report["passed"])

    def test_validation_runner_still_passes(self):
        with TemporaryDirectory() as temp_dir:
            create_full_view_fixture(temp_dir)
            generate_views(temp_dir)
            report = run_validators(temp_dir)

        self.assertTrue(report["passed"])


if __name__ == "__main__":
    unittest.main()
