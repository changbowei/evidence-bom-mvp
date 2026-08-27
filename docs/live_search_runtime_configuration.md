# Live Search Runtime Configuration

The baseline needs no configuration file and defaults to disabled. The future
contract fields are `live_search_enabled`, `network_access_allowed`,
`provider_clients_enabled`, `provider_id`, `maximum_results`,
`timeout_seconds`, `requests_per_minute`, domain allow/deny lists,
`audit_queries`, `redact_credentials_in_logs`, and
`candidate_only_output_required`.

Current required values are false for live search, network access, and provider
clients, and true for candidate-only output, query auditing, and credential
redaction. No committed configuration may enable a provider. Environment
variables cannot silently change these values.

Future execution requires both explicit enabled configuration and a separate
operator confirmation. Configuration alone never authorizes execution. The
current adapter remains blocked even if an in-memory request expresses live
search intent.
