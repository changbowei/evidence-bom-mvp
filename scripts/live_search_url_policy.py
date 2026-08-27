"""Non-fetching URL policy for external search-result candidates."""

from __future__ import annotations

import ipaddress
from typing import Any, Sequence
from urllib.parse import SplitResult, urlsplit, urlunsplit


def validate_search_result_url(
    url: str,
    *,
    domain_allowlist: Sequence[str] | None = None,
    domain_denylist: Sequence[str] | None = None,
    allow_http: bool = True,
) -> dict[str, Any]:
    """Parse and classify a candidate URL without DNS or network activity."""
    violations: list[dict[str, str]] = []
    try: parsed = urlsplit(str(url).strip())
    except ValueError as error: return _result(url, "", "", [{"rule": "malformed_url", "message": str(error)}])
    schemes = {"https"} | ({"http"} if allow_http else set())
    if parsed.scheme.lower() not in schemes: violations.append({"rule": "scheme", "message": "only permitted HTTP schemes are accepted"})
    hostname = (parsed.hostname or "").rstrip(".").lower()
    if not hostname: violations.append({"rule": "hostname", "message": "hostname is required"})
    if hostname == "localhost" or hostname.endswith(".localhost"): violations.append({"rule": "localhost", "message": "localhost is forbidden"})
    try: address = ipaddress.ip_address(hostname.strip("[]"))
    except ValueError: address = None
    if address and (address.is_private or address.is_loopback or address.is_link_local or address.is_reserved or address.is_unspecified):
        violations.append({"rule": "private_network", "message": "loopback and private-network addresses are forbidden"})
    allowlist = [_domain(item) for item in domain_allowlist or []]
    denylist = [_domain(item) for item in domain_denylist or []]
    if allowlist and not any(_domain_matches(hostname, item) for item in allowlist): violations.append({"rule": "domain_allowlist", "message": "hostname is not allowlisted"})
    if any(_domain_matches(hostname, item) for item in denylist): violations.append({"rule": "domain_denylist", "message": "hostname is denylisted"})
    normalized = ""
    if parsed.scheme and hostname:
        host = hostname if ":" not in hostname else f"[{hostname}]"
        port = parsed.port
        default_port = (parsed.scheme.lower() == "https" and port == 443) or (parsed.scheme.lower() == "http" and port == 80)
        netloc = host + (f":{port}" if port and not default_port else "")
        normalized = urlunsplit(SplitResult(parsed.scheme.lower(), netloc, parsed.path or "/", parsed.query, ""))
    return _result(url, hostname, normalized, violations)


def normalize_candidate_url(url: str) -> str:
    result = validate_search_result_url(url)
    return str(result.get("normalized_url", "")) if result["passed"] else ""


def _domain(value: str) -> str: return str(value).strip().lower().lstrip(".").rstrip(".")
def _domain_matches(hostname: str, domain: str) -> bool: return bool(domain) and (hostname == domain or hostname.endswith("." + domain))
def _result(url: str, hostname: str, normalized: str, violations: list[dict[str, str]]) -> dict[str, Any]:
    try: fragment_removed = bool(urlsplit(str(url)).fragment)
    except ValueError: fragment_removed = False
    return {"status": "accepted" if not violations else "rejected", "passed": not violations, "original_url": str(url), "normalized_hostname": hostname, "normalized_url": normalized, "fragment_removed": fragment_removed, "network_access_performed": False, "violations": violations}
