import unittest

from scripts.live_search_url_policy import validate_search_result_url


class LiveSearchUrlPolicyTests(unittest.TestCase):
    def test_http_and_https_are_accepted_without_fetch(self):
        for url in ("https://example.com/path#fragment", "http://example.com/path"):
            result = validate_search_result_url(url)
            self.assertTrue(result["passed"]); self.assertFalse(result["network_access_performed"])
        self.assertNotIn("#", validate_search_result_url("https://example.com/a#b")["normalized_url"])

    def test_unsafe_schemes_hosts_and_ips_are_rejected(self):
        urls = ("file:///tmp/a", "javascript:alert(1)", "data:text/plain,x", "http://localhost/a", "http://127.0.0.1/a", "http://10.0.0.1/a", "http://192.168.1.1/a")
        for url in urls:
            with self.subTest(url=url): self.assertFalse(validate_search_result_url(url)["passed"])

    def test_allowlist_and_denylist(self):
        self.assertTrue(validate_search_result_url("https://docs.example.com/a", domain_allowlist=["example.com"])["passed"])
        self.assertFalse(validate_search_result_url("https://other.example/a", domain_allowlist=["example.com"])["passed"])
        self.assertFalse(validate_search_result_url("https://bad.example.com/a", domain_denylist=["bad.example.com"])["passed"])


if __name__ == "__main__": unittest.main()
