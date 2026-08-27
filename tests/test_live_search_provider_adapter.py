import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.live_search_provider_adapter import (
    build_provider_execution_plan, execute_provider_search,
    get_provider_adapter_status, run_provider_adapter_contract_check,
    write_provider_adapter_report,
)
from scripts.live_search_provider_contract import build_search_request


class LiveSearchProviderAdapterTests(unittest.TestCase):
    def test_status_and_plan_remain_disabled(self):
        with TemporaryDirectory() as root:
            status = get_provider_adapter_status(root)
            self.assertFalse(status["live_search_enabled"]); self.assertFalse(status["network_access_allowed"])
            self.assertFalse(status["provider_clients_enabled"]); self.assertFalse(status["provider_execution_allowed"])
            plan = build_provider_execution_plan(root, build_search_request("query", "device", live_search_requested=True))
            self.assertFalse(plan["provider_execution_allowed"])

    def test_confirmation_cannot_override_disabled_execution(self):
        with TemporaryDirectory() as root:
            plan = build_provider_execution_plan(root, build_search_request("query", "device", live_search_requested=True))
            result = execute_provider_search(root, plan, confirm_live_search=True)
            self.assertEqual("blocked", result["status"]); self.assertFalse(result["allowed"])
            self.assertFalse(result["network_access_performed"])
            self.assertEqual([0, 0, 0, 0], [result[x] for x in ("source_created_count", "evidence_created_count", "claim_created_count", "bom_created_count")])

    def test_adapter_check_reports_and_writes_no_stores(self):
        with TemporaryDirectory() as root:
            report = run_provider_adapter_contract_check(root)
            self.assertTrue(report["passed"])
            write_provider_adapter_report(root, report)
            self.assertTrue((Path(root) / "views/live_search_provider_adapter_report.json").is_file())
            self.assertFalse((Path(root) / "stores").exists())


if __name__ == "__main__": unittest.main()
