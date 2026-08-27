"""Deterministic local provider fixture reader for contract tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


FIXTURE_PATH = "fixtures/live_search_provider_contract_001/provider_response.json"


class FakeLiveSearchProviderError(ValueError):
    """Raised when the local provider fixture is malformed."""


def load_fake_provider_response(root: Path | str, fixture_path: Path | str = FIXTURE_PATH) -> dict[str, Any]:
    path = Path(fixture_path); path = path if path.is_absolute() else Path(root) / path
    if not path.is_file(): raise FakeLiveSearchProviderError("fake provider fixture does not exist")
    try: data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error: raise FakeLiveSearchProviderError("fake provider fixture is invalid JSON") from error
    if not isinstance(data, dict) or data.get("provider_id") != "offline_fake_provider" or not isinstance(data.get("results"), list):
        raise FakeLiveSearchProviderError("fake provider fixture has an invalid shape")
    return data


def execute_fake_provider(root: Path | str, fixture_path: Path | str = FIXTURE_PATH) -> dict[str, Any]:
    response = load_fake_provider_response(root, fixture_path)
    return {**response, "network_access_performed": False, "credentials_required": False, "deterministic": True}
