import json
import unittest

from scripts.live_search_credentials import (
    audit_safe_credential_metadata, describe_credential_status,
    detect_accidental_secret_logging, redact_secret,
    validate_credential_configuration,
)


class LiveSearchCredentialsTests(unittest.TestCase):
    def test_baseline_requires_no_credential(self):
        status = describe_credential_status("offline_fake_provider")
        self.assertFalse(status["credential_required_in_baseline"])
        self.assertFalse(status["credential_loaded"])
        self.assertFalse(status["credential_presence_enables_search"])

    def test_secret_redaction_and_audit_safe_serialization(self):
        secret = "fake-secret-value"
        redacted = redact_secret({"authorization": secret, "message": f"token={secret}"}, secret)
        safe = audit_safe_credential_metadata("provider", {"credential": secret, "message": secret}, secret)
        serialized = json.dumps({"redacted": redacted, "safe": safe})
        self.assertNotIn(secret, serialized)
        self.assertTrue(detect_accidental_secret_logging(safe, secret)["passed"])

    def test_inline_secret_configuration_is_rejected(self):
        self.assertFalse(validate_credential_configuration({"client_secret": "fake"})["passed"])
        self.assertTrue(validate_credential_configuration({"credential_reference": "runtime-secret:provider"})["passed"])


if __name__ == "__main__": unittest.main()
