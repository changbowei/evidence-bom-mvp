import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.fake_live_search_provider import execute_fake_provider
from scripts.fixture_registry import list_fixtures
from scripts.live_search_provider_contract_demo import run_live_search_provider_contract_demo


REPO_ROOT = Path(__file__).resolve().parents[1]


class LiveSearchProviderContractDemoTests(unittest.TestCase):
    def test_provider_contract_fixture_is_not_a_knowledge_fixture(self):
        self.assertNotIn("live_search_provider_contract_001", list_fixtures(REPO_ROOT))

    def test_fake_provider_is_deterministic_offline_and_read_only(self):
        with TemporaryDirectory() as root:
            fixture = Path(root) / "fixtures/live_search_provider_contract_001"; fixture.mkdir(parents=True)
            shutil.copy2(REPO_ROOT / "fixtures/live_search_provider_contract_001/provider_response.json", fixture / "provider_response.json")
            first = execute_fake_provider(root); second = execute_fake_provider(root)
            self.assertEqual(first, second); self.assertFalse(first["network_access_performed"]); self.assertFalse(first["credentials_required"])
            report = run_live_search_provider_contract_demo(root)
            self.assertTrue(report["passed"]); self.assertEqual(4, report["normalized_result_count"])
            self.assertEqual(1, report["unsafe_result_count"]); self.assertEqual(1, report["duplicate_result_count"])
            self.assertTrue(report["candidate_only_boundary_passed"])
            self.assertFalse((Path(root) / "stores").exists())


if __name__ == "__main__": unittest.main()
