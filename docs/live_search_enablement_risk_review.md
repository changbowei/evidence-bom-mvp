# Live Search Enablement Risk Review

## Recommendation

Recommendation: **CONDITIONAL_GO**

The provider-neutral contract, disabled execution boundary, URL policy,
credential-reference policy, offline fake provider, and candidate-only gate are
ready for one explicitly opt-in provider integration step. Real provider
execution remains disabled. No network-connected release check is authorized.

## Risk Register

| Risk | Severity | Mitigation | Release blocker | Owner/module | Validation method |
|---|---|---|---|---|---|
| Provider trust boundary | High | Treat every response as untrusted candidate data | Yes | provider contract | Candidate-only validation |
| Untrusted titles | High | Store as data; never execute instructions | Yes | provider contract | Injection fixture assertions |
| Untrusted snippets | Critical | Mark `not_evidence`; require later cache and qualification | Yes | provider contract | Schema tests |
| Malicious snippets | Critical | Preserve, flag, and prevent control-plane use | Yes | untrusted-content policy | Adversarial fixture |
| Prompt injection in snippets/pages | Critical | Never route text into configuration, decisions, or policy | Yes | downstream boundary | Negative tests and review |
| Search poisoning | High | Candidate-only output and independent Source qualification | Yes | readiness gate | Poisoning-policy check |
| SEO poisoning | High | Rank is not authority; domain policy and operator selection | Yes | URL/provider policy | Rank-boundary tests |
| Malicious redirects | High | Preserve final/redirect provenance in future transport; revalidate URLs | Yes | future transport | Mock redirect tests |
| Tracking URLs | Medium | Normalize URL and preserve original provenance | No | URL policy | Normalization tests |
| Duplicate results | Medium | Deterministically flag canonical-like duplicates | No | contract demo | Duplicate fixture |
| Canonical URL ambiguity | Medium | Never merge truth automatically | No | contract demo | Fragment/canonical tests |
| Provider ranking bias | High | `rank_is_not_authority` is mandatory | Yes | provider contract | Schema tests |
| Stale results | Medium | Preserve result timestamp and retrieval notes | No | provider contract | Provenance tests |
| Cached/stale provider responses | Medium | Record provider mode and timestamps | No | future transport | Fake cached-response tests |
| Rate limiting | High | Bounded request rate, no implicit retry storm | Yes | runtime transport | Simulated 429 tests |
| Timeout behavior | High | Default 10 seconds, hard maximum 30 seconds | Yes | runtime config | Boundary tests |
| Provider outage | High | Fail atomically with zero knowledge mutation | Yes | provider adapter | Failure tests |
| Partial responses | High | Validate complete response before payload creation | Yes | provider contract | Malformed fixture tests |
| Malformed responses | High | Reject before candidate payload creation | Yes | provider contract | Contract tests |
| Authentication failure | High | Block safely and never persist credential data | Yes | credential boundary | Offline failure tests |
| Credential leakage | Critical | External references and recursive redaction only | Yes | credentials module | Secret sentinel tests |
| Logs containing secrets | Critical | Redact before report/audit serialization | Yes | credentials module | Serialization tests |
| Query privacy | High | Explicit operator attribution and future query-audit policy | Yes | runtime config | Configuration review |
| Operator attribution | High | Require non-empty `requested_by` and search-run ID | Yes | provider contract | Request validation |
| Failure atomicity | Critical | Create payload only after full validation; zero store mutation on failure | Yes | provider adapter | Store snapshots |
| Audit requirements | High | Search-run provenance required; credentials excluded | Yes | provider contract | Audit-safe metadata tests |
| Deterministic downstream behavior | Critical | Stop at candidate payload; existing intake remains separate | Yes | contract demo | Candidate-only tests |
| Offline tests | High | Fake provider fixture is mandatory | Yes | fake provider | Test suite |
| Release-check network prohibition | Critical | Release checks use local fixtures and disabled adapters only | Yes | readiness gate | Runtime marker scan |

## Decision Conditions

Step 60 may add one provider transport only if configuration and explicit
operator confirmation are both required, failures are atomic, credentials are
external and redacted, provider responses normalize through this contract, and
output stops at Search Result Candidates. Any direct Source, Evidence, Claim,
or BOM creation changes the recommendation to **NO_GO**.
