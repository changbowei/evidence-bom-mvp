import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.live_search_readiness_check import REQUIRED_DOCS, run_live_search_readiness_check


REPO_ROOT = Path(__file__).resolve().parents[1]


def prepare_root(root):
    root = Path(root)
    for relative in REQUIRED_DOCS:
        target = root / relative; target.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(REPO_ROOT / relative, target)
    fixture = root / "fixtures/live_search_provider_contract_001"; fixture.mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "fixtures/live_search_provider_contract_001/provider_response.json", fixture / "provider_response.json")
    views = root / "views"; views.mkdir()
    for filename in ("operator_workflow_release_report.json", "web_search_mock_release_report.json", "web_v0_2_release_report.json", "operator_search_to_bom_demo_report.json"):
        shutil.copy2(REPO_ROOT / "views" / filename, views / filename)
    (root / "stores/audit").mkdir(parents=True)


class LiveSearchReadinessCheckTests(unittest.TestCase):
    def test_valid_baseline_generates_conditional_go_report(self):
        with TemporaryDirectory() as root:
            prepare_root(root); report = run_live_search_readiness_check(root, include_baselines=False)
            self.assertTrue(report["passed"]); self.assertEqual("CONDITIONAL_GO", report["risk_recommendation"])
            self.assertEqual("ready_for_opt_in_real_provider_integration", report["next_step_recommendation"])
            self.assertFalse(report["live_search_enabled"]); self.assertFalse(report["network_access_allowed"])
            self.assertFalse(report["provider_clients_enabled"]); self.assertFalse(report["real_provider_execution_allowed"])
            self.assertEqual([0, 0, 0, 0], [report[x] for x in ("source_created_count", "evidence_created_count", "claim_created_count", "bom_created_count")])
            self.assertTrue((Path(root) / "views/live_search_readiness_report.json").is_file()); self.assertTrue((Path(root) / "views/live_search_readiness_report.md").is_file())
            self.assertEqual(1, len(list((Path(root) / "stores/audit").glob("*.json"))))

    def test_required_policies_and_risk_review_are_enforced(self):
        for relative in ("docs/live_search_enablement_risk_review.md", "docs/live_search_credentials_policy.md", "docs/live_search_runtime_safety.md", "docs/search_result_untrusted_content_policy.md"):
            with self.subTest(relative=relative), TemporaryDirectory() as root:
                prepare_root(root); (Path(root) / relative).unlink()
                self.assertFalse(run_live_search_readiness_check(root, include_baselines=False)["passed"])

    def test_enabled_config_blocks_readiness(self):
        for field in ("live_search_enabled", "network_access_allowed", "provider_clients_enabled"):
            with self.subTest(field=field), TemporaryDirectory() as root:
                prepare_root(root); config = Path(root) / "config/live_search_runtime_config.json"; config.parent.mkdir(); config.write_text(json.dumps({field: True}), encoding="utf-8")
                self.assertFalse(run_live_search_readiness_check(root, include_baselines=False)["passed"])

    def test_adapter_execution_or_knowledge_creation_blocks_readiness(self):
        base = {"status": "passed", "passed": True, "live_search_enabled": False, "network_access_allowed": False, "provider_clients_enabled": False, "provider_execution_allowed": False, "candidate_only_output_required": True, "source_created_count": 0, "evidence_created_count": 0, "claim_created_count": 0, "bom_created_count": 0, "blocking_issues": []}
        for field in ("provider_execution_allowed", "source_created_count", "evidence_created_count", "claim_created_count", "bom_created_count"):
            with self.subTest(field=field), TemporaryDirectory() as root:
                prepare_root(root); altered = dict(base); altered[field] = True if field == "provider_execution_allowed" else 1
                with patch("scripts.live_search_readiness_check.run_provider_adapter_contract_check", return_value=altered):
                    self.assertFalse(run_live_search_readiness_check(root, include_baselines=False)["passed"])

    def test_operator_release_regression_blocks_readiness(self):
        with TemporaryDirectory() as root:
            prepare_root(root); path = Path(root) / "views/operator_workflow_release_report.json"; data = json.loads(path.read_text()); data["passed"] = False; path.write_text(json.dumps(data), encoding="utf-8")
            self.assertFalse(run_live_search_readiness_check(root, include_baselines=False)["passed"])


if __name__ == "__main__": unittest.main()
