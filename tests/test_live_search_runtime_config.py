import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.live_search_runtime_config import get_live_search_runtime_config


class LiveSearchRuntimeConfigTests(unittest.TestCase):
    def test_defaults_are_disabled_and_candidate_only(self):
        with TemporaryDirectory() as root:
            config = get_live_search_runtime_config(root)
            self.assertFalse(config["live_search_enabled"])
            self.assertFalse(config["network_access_allowed"])
            self.assertFalse(config["provider_clients_enabled"])
            self.assertTrue(config["candidate_only_output_required"])

    def test_environment_cannot_silently_enable(self):
        with TemporaryDirectory() as root, patch.dict(os.environ, {"LIVE_SEARCH_ENABLED": "true", "NETWORK_ACCESS_ALLOWED": "true"}):
            config = get_live_search_runtime_config(root)
            self.assertFalse(config["live_search_enabled"]); self.assertFalse(config["network_access_allowed"])

    def test_committed_style_enabled_config_is_rejected(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "config/live_search_runtime_config.json"; path.parent.mkdir()
            path.write_text(json.dumps({"live_search_enabled": True}), encoding="utf-8")
            with self.assertRaises(ValueError): get_live_search_runtime_config(root)


if __name__ == "__main__": unittest.main()
