import unittest

from scripts.live_search_provider_contract import (
    LiveSearchProviderContractError, build_search_request,
    build_search_result_candidate_payload, normalize_provider_result,
    validate_candidate_only_output, validate_search_request,
)


class LiveSearchProviderContractTests(unittest.TestCase):
    def test_valid_request_and_intent_metadata(self):
        request = build_search_request("housing material", "demo device", live_search_requested=True)
        self.assertTrue(validate_search_request(request)["passed"])
        self.assertTrue(request["live_search_requested"])
        self.assertTrue(request["candidate_only_output_required"])

    def test_missing_query_or_context_is_rejected(self):
        with self.assertRaises(LiveSearchProviderContractError): build_search_request("", "device")
        with self.assertRaises(LiveSearchProviderContractError): build_search_request("query", "")

    def test_candidate_only_is_required(self):
        request = build_search_request("query", "device"); request["candidate_only_output_required"] = False
        self.assertFalse(validate_search_request(request)["passed"])

    def test_normalized_result_has_non_truth_boundaries(self):
        request = build_search_request("query", "device")
        result = normalize_provider_result(request, {"id": "r1", "title": "Title", "url": "https://example.com", "snippet": "text"}, 1)
        self.assertEqual("not_evidence", result["evidence_status"])
        self.assertEqual("not_source", result["source_status"])
        self.assertTrue(result["rank_is_not_authority"])
        self.assertTrue(result["snippet_is_not_evidence"])
        self.assertTrue(result["url_is_not_evidence"])
        payload = build_search_result_candidate_payload(request, [result])
        self.assertTrue(validate_candidate_only_output(payload)["passed"])

    def test_direct_knowledge_creation_flags_are_rejected(self):
        request = build_search_request("query", "device")
        result = normalize_provider_result(request, {"id": "r1", "title": "Title", "url": "https://example.com"}, 1)
        payload = build_search_result_candidate_payload(request, [result])
        for field in ("source_creation_allowed", "evidence_creation_allowed", "claim_creation_allowed", "bom_creation_allowed"):
            with self.subTest(field=field):
                altered = dict(payload); altered[field] = True
                self.assertFalse(validate_candidate_only_output(altered)["passed"])


if __name__ == "__main__": unittest.main()
