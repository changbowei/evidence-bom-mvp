import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_fast_checks, run_web_checks
from scripts.mvp_release_check import run_mvp_release_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_web_device_001_candidate_conversion import run_web_device_001_candidate_conversion
from scripts.validation_runner import run_validators
from scripts.web_bom_integration_applier import run_web_bom_integration_application_check
from scripts.web_bom_integration_gate import run_web_bom_integration_gate_check
from scripts.web_claim_qualification_gate import run_web_claim_qualification_gate_check
from scripts.web_manual_e2e_closure import (
    BOM_ITEM_ID,
    CACHE_ARTIFACT_ID,
    CLAIM_MATERIAL_ID,
    CLAIM_PACKET_ID,
    CLAIM_PROCESS_ID,
    EVIDENCE_PACKET_ID,
    QUALIFICATION_APPLICATION_ID,
    QUALIFICATION_DECISION_ID,
    REVIEW_APPLICATION_ID,
    REVIEW_DECISION_ID,
    REVIEW_PACKET_ID,
    SOURCE_ID,
    SOURCE_PACKET_ID,
    run_web_manual_e2e_closure,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


def prepare_closure_root(root):
    root_path = Path(root)
    shutil.copy2(REPO_ROOT / "README.md", root_path / "README.md")
    for directory in ("docs", "fixtures", "stores", "views", "sources", "extracted", "policies"):
        source = REPO_ROOT / directory
        target = root_path / directory
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)


def read_json(root, relative_path):
    return json.loads((Path(root) / relative_path).read_text(encoding="utf-8"))


def write_json(root, relative_path, data):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def unlink(root, relative_path):
    path = Path(root) / relative_path
    if path.exists():
        path.unlink()


def run_light(root):
    return run_web_manual_e2e_closure(root, include_baseline=False)


def snapshot_store(root, store):
    store_dir = Path(root) / "stores" / store
    if not store_dir.exists():
        return {}
    return {
        path.name: path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(store_dir.glob("*.json"))
    }


class WebManualE2EClosureTests(unittest.TestCase):
    def test_closure_report_json_and_markdown_are_created_for_valid_state(self):
        with TemporaryDirectory() as temp_dir:
            prepare_closure_root(temp_dir)

            report = run_web_manual_e2e_closure(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual("web_device_001_candidate_conversion", report["fixture_id"])
            self.assertTrue((Path(temp_dir) / "views/web_manual_e2e_closure_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/web_manual_e2e_closure_report.md").is_file())
            self.assertFalse(report["blocking_issues"])

    def test_required_chain_missing_objects_fail(self):
        cases = [
            ("stores/lifecycle", SOURCE_PACKET_ID),
            ("stores/source", SOURCE_ID),
            ("sources/web_cache", CACHE_ARTIFACT_ID),
            ("stores/lifecycle", EVIDENCE_PACKET_ID),
            ("stores/lifecycle", CLAIM_PACKET_ID),
            ("stores/review", REVIEW_PACKET_ID),
            ("stores/review", REVIEW_DECISION_ID),
            ("stores/review", REVIEW_APPLICATION_ID),
            ("stores/evidence", "evidence_web_device_001_housing_material_abs"),
            ("stores/claim", CLAIM_MATERIAL_ID),
            ("stores/review", QUALIFICATION_DECISION_ID),
            ("stores/review", QUALIFICATION_APPLICATION_ID),
            ("stores/bom", BOM_ITEM_ID),
        ]
        for directory, object_id in cases:
            with self.subTest(object_id=object_id):
                with TemporaryDirectory() as temp_dir:
                    prepare_closure_root(temp_dir)
                    unlink(temp_dir, f"{directory}/{object_id}.json")

                    self.assertFalse(run_light(temp_dir)["passed"])

    def test_unqualified_source_and_claim_state_fail(self):
        with TemporaryDirectory() as temp_dir:
            prepare_closure_root(temp_dir)
            source = read_json(temp_dir, f"stores/source/{SOURCE_ID}.json")
            source["qualification_status"] = "pending"
            write_json(temp_dir, f"stores/source/{SOURCE_ID}.json", source)

            self.assertFalse(run_light(temp_dir)["passed"])

        with TemporaryDirectory() as temp_dir:
            prepare_closure_root(temp_dir)
            claim = read_json(temp_dir, f"stores/claim/{CLAIM_MATERIAL_ID}.json")
            claim["status"] = "candidate"
            write_json(temp_dir, f"stores/claim/{CLAIM_MATERIAL_ID}.json", claim)

            self.assertFalse(run_light(temp_dir)["passed"])

    def test_process_claim_must_remain_bom_ineligible(self):
        with TemporaryDirectory() as temp_dir:
            prepare_closure_root(temp_dir)
            claim = read_json(temp_dir, f"stores/claim/{CLAIM_PROCESS_ID}.json")
            claim["bom_integration_eligible"] = True
            write_json(temp_dir, f"stores/claim/{CLAIM_PROCESS_ID}.json", claim)

            self.assertFalse(run_light(temp_dir)["passed"])

    def test_bom_item_support_and_material_boundaries_fail_when_broken(self):
        cases = [
            ("supporting_evidence", ["evidence_web_device_001_housing_exists"]),
            ("supporting_claims", ["web_evidence_candidate_packet_web_device_001_000001_candidate_001"]),
            ("material_field_group", None),
            ("selected_process", "bad"),
            ("manufacturing_feasibility", "bad"),
            ("reliability_score", 1),
        ]
        for field, value in cases:
            with self.subTest(field=field):
                with TemporaryDirectory() as temp_dir:
                    prepare_closure_root(temp_dir)
                    item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")
                    if value is None:
                        item.pop(field, None)
                    else:
                        item[field] = value
                    write_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json", item)

                    self.assertFalse(run_light(temp_dir)["passed"])

    def test_bom_item_material_abs_and_unknown_grade_are_required(self):
        with TemporaryDirectory() as temp_dir:
            prepare_closure_root(temp_dir)
            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")
            item["material_field_group"]["material_name"] = "UNKNOWN"
            write_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json", item)

            self.assertFalse(run_light(temp_dir)["passed"])

        with TemporaryDirectory() as temp_dir:
            prepare_closure_root(temp_dir)
            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")
            item["material_field_group"]["material_grade"] = "ABS-GF"
            write_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json", item)

            self.assertFalse(run_light(temp_dir)["passed"])

    def test_generated_view_checks_fail_for_missing_web_item_abs_or_truth_marker(self):
        cases = [
            lambda text: text.replace(BOM_ITEM_ID, "item_missing"),
            lambda text: text.replace("ABS", "UNKNOWN"),
            lambda text: text + "\nsource_of_truth: true\n",
        ]
        for mutate in cases:
            with self.subTest(case=cases.index(mutate)):
                with TemporaryDirectory() as temp_dir:
                    prepare_closure_root(temp_dir)
                    path = Path(temp_dir) / "views/evidence_bom_view.md"
                    path.write_text(mutate(path.read_text(encoding="utf-8")), encoding="utf-8")

                    self.assertFalse(run_light(temp_dir)["passed"])

    def test_closure_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_closure_root(temp_dir)
            before = len(list_audit_events(temp_dir))

            report = run_light(temp_dir)
            events = list_audit_events(temp_dir)

            self.assertTrue(report["passed"])
            self.assertGreater(len(events), before)
            self.assertIn("web_manual_e2e_closure_check_run", {event["event"] for event in events})

    def test_closure_checker_does_not_mutate_knowledge_stores(self):
        with TemporaryDirectory() as temp_dir:
            prepare_closure_root(temp_dir)
            stores = ("source", "evidence", "claim", "bom", "review", "lifecycle")
            before = {store: snapshot_store(temp_dir, store) for store in stores}

            self.assertTrue(run_light(temp_dir)["passed"])

            after = {store: snapshot_store(temp_dir, store) for store in stores}
            self.assertEqual(before, after)

    def test_baseline_checks_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_closure_root(temp_dir)

            self.assertTrue(run_fast_checks(temp_dir)["passed"])
            self.assertTrue(run_web_checks(temp_dir)["passed"])
            self.assertTrue(run_web_bom_integration_application_check(temp_dir)["passed"])
            self.assertTrue(run_web_bom_integration_gate_check(temp_dir)["passed"])
            self.assertTrue(run_web_claim_qualification_gate_check(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])
            self.assertTrue(run_mvp_release_check(temp_dir)["passed"])
            self.assertTrue(run_web_device_001_candidate_conversion(temp_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
