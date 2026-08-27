import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_recorder import list_audit_events
from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_fast_checks, run_release_checks, run_web_checks
from scripts.mvp_release_check import run_mvp_release_check
from scripts.mvp_toolkit import run_core_checks
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.web_bom_integration_applier import run_web_bom_integration_application_check
from scripts.web_bom_integration_gate import run_web_bom_integration_gate_check
from scripts.web_claim_qualification_gate import run_web_claim_qualification_gate_check
from scripts.web_manual_e2e_closure import run_web_manual_e2e_closure
from scripts.web_v0_2_release_check import (
    BOM_ITEM_ID,
    CLAIM_HOUSING_ID,
    CLAIM_MATERIAL_ID,
    CLAIM_PROCESS_ID,
    RELEASE_CANDIDATE,
    RELEASE_RECOMMENDATION,
    check_controlled_web_bom_item,
    check_v0_1_baseline,
    check_web_manual_e2e_closure,
    run_web_v0_2_release_check,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


def prepare_release_root(root):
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


def write_text(root, relative_path, text):
    path = Path(root) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def snapshot_stores(root):
    snapshot = {}
    for store in ("source", "evidence", "claim", "bom", "review", "lifecycle"):
        store_dir = Path(root) / "stores" / store
        snapshot[store] = {
            path.name: path.read_text(encoding="utf-8")
            for path in sorted(store_dir.glob("*.json"))
        } if store_dir.exists() else {}
    return snapshot


def run_light(root):
    return run_web_v0_2_release_check(root, include_baseline=False)


class WebV02ReleaseCheckTests(unittest.TestCase):
    def test_release_report_json_and_markdown_are_created(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)

            report = run_light(temp_dir)

            self.assertTrue(report["passed"])
            self.assertEqual(RELEASE_CANDIDATE, report["release_candidate"])
            self.assertEqual(RELEASE_RECOMMENDATION, report["release_recommendation"])
            self.assertTrue((Path(temp_dir) / "views/web_v0_2_release_report.json").is_file())
            self.assertTrue((Path(temp_dir) / "views/web_v0_2_release_report.md").is_file())

    def test_full_release_checker_verifies_v0_1_baseline(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)

            baseline = check_v0_1_baseline(temp_dir)
            report = run_web_v0_2_release_check(temp_dir)

            self.assertTrue(baseline["passed"])
            self.assertTrue(report["passed"])
            self.assertEqual(RELEASE_RECOMMENDATION, report["release_recommendation"])
            names = {check["check_name"] for check in report["v0_1_baseline_checks"]["checks"]}
            self.assertIn("mvp_release_check", names)
            self.assertIn("check_profiles_fast", names)
            self.assertIn("check_profiles_web", names)

    def test_release_checker_verifies_manual_closure_and_controlled_web_bom_item(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)

            closure = check_web_manual_e2e_closure(temp_dir)
            bom = check_controlled_web_bom_item(temp_dir)
            report = run_light(temp_dir)

            self.assertTrue(closure["passed"])
            self.assertTrue(bom["passed"])
            self.assertTrue(report["web_manual_e2e_checks"]["passed"])
            self.assertTrue(report["web_bom_item_checks"]["passed"])
            item = read_json(temp_dir, f"stores/bom/{BOM_ITEM_ID}.json")
            material = item["material_field_group"]
            self.assertEqual("material_known", material["material_status"])
            self.assertEqual("ABS", material["material_name"])
            self.assertEqual("unknown", material["material_grade"]["status"])
            self.assertEqual("unknown", material["material_composition"]["status"])
            self.assertIn(CLAIM_HOUSING_ID, item["supporting_claims"])
            self.assertFalse(any(value.startswith("evidence_") for value in item["supporting_claims"]))
            view_text = (Path(temp_dir) / "views/evidence_bom_view.md").read_text(encoding="utf-8")
            self.assertIn(BOM_ITEM_ID, view_text)
            self.assertIn("material_known", view_text)
            self.assertIn("ABS", view_text)

    def test_release_checker_fails_for_broken_bom_item_material_and_support(self):
        cases = [
            ("missing_bom", lambda root: (Path(root) / f"stores/bom/{BOM_ITEM_ID}.json").unlink()),
            ("missing_abs", lambda root: _mutate_item(root, lambda item: item["material_field_group"].update({"material_name": "UNKNOWN"}))),
            ("direct_evidence_support", lambda root: _mutate_item(root, lambda item: item.update({"supporting_claims": ["evidence_web_device_001_housing_exists"]}))),
            ("process_claim_bom_field", lambda root: _mutate_item(root, lambda item: item.update({"process_field": CLAIM_PROCESS_ID}))),
            ("material_grade_inferred", lambda root: _mutate_item(root, lambda item: item["material_field_group"].update({"material_grade": "ABS-GF"}))),
        ]
        for name, mutate in cases:
            with self.subTest(name=name):
                with TemporaryDirectory() as temp_dir:
                    prepare_release_root(temp_dir)
                    mutate(temp_dir)

                    self.assertFalse(run_light(temp_dir)["passed"])

    def test_release_checker_fails_for_boundary_markers(self):
        cases = [
            ("selected_process", lambda root: _mutate_item(root, lambda item: item.update({"selected_process": "bad"}))),
            ("manufacturing_feasibility", lambda root: _mutate_item(root, lambda item: item.update({"manufacturing_feasibility": "bad"}))),
            ("reliability_score", lambda root: _mutate_item(root, lambda item: item.update({"reliability_score": 1}))),
            ("source_of_truth", lambda root: _mutate_item(root, lambda item: item.update({"source_of_truth": True}))),
            ("view_truth", lambda root: write_text(root, "views/evidence_bom_view.md", "generated_view: true\nsource_of_truth: true\n")),
        ]
        for name, mutate in cases:
            with self.subTest(name=name):
                with TemporaryDirectory() as temp_dir:
                    prepare_release_root(temp_dir)
                    mutate(temp_dir)

                    self.assertFalse(run_light(temp_dir)["passed"])

    def test_release_checker_fails_for_runtime_or_provider_markers(self):
        cases = [
            "requests.get('https://example.com')\n",
            "OPENAI_API_KEY = 'required'\n",
        ]
        for text in cases:
            with self.subTest(text=text):
                with TemporaryDirectory() as temp_dir:
                    prepare_release_root(temp_dir)
                    write_text(temp_dir, "scripts/bad_runtime.py", text)

                    self.assertFalse(run_light(temp_dir)["passed"])

    def test_release_checker_creates_audit_event(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)
            before = len(list_audit_events(temp_dir))

            report = run_light(temp_dir)
            events = list_audit_events(temp_dir)

            self.assertTrue(report["passed"])
            self.assertGreater(len(events), before)
            self.assertIn("web_v0_2_release_check_run", {event["event"] for event in events})

    def test_release_checker_does_not_mutate_knowledge_stores(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)
            before = snapshot_stores(temp_dir)

            self.assertTrue(run_light(temp_dir)["passed"])

            self.assertEqual(before, snapshot_stores(temp_dir))

    def test_compatibility_checks_still_pass(self):
        with TemporaryDirectory() as temp_dir:
            prepare_release_root(temp_dir)

            self.assertTrue(run_fast_checks(temp_dir)["passed"])
            self.assertTrue(run_web_checks(temp_dir)["passed"])
            self.assertTrue(run_release_checks(temp_dir)["passed"])
            self.assertTrue(run_web_manual_e2e_closure(temp_dir)["passed"])
            self.assertTrue(run_web_bom_integration_application_check(temp_dir)["passed"])
            self.assertTrue(run_web_bom_integration_gate_check(temp_dir)["passed"])
            self.assertTrue(run_web_claim_qualification_gate_check(temp_dir)["passed"])
            self.assertTrue(scan_forbidden_patterns(temp_dir)["passed"])
            self.assertTrue(run_validators(temp_dir)["passed"])
            self.assertTrue(replay_audit(temp_dir)["passed"])
            self.assertTrue(run_core_checks(temp_dir)["passed"])
            self.assertTrue(run_mvp_release_check(temp_dir)["passed"])


def _mutate_item(root, mutator):
    item = read_json(root, f"stores/bom/{BOM_ITEM_ID}.json")
    mutator(item)
    write_json(root, f"stores/bom/{BOM_ITEM_ID}.json", item)


if __name__ == "__main__":
    unittest.main()
