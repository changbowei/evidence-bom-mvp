# Live Search Credentials Policy

Credentials are external runtime references, never repository data. The
baseline requires no credential and never loads one. Credential presence does
not enable search; enabled configuration and explicit operator confirmation
remain separate requirements.

Secrets must never be committed or written to lifecycle packets, Sources,
Evidence, Claims, BOM Items, reports, logs, or Audit Events. Reports and audit
metadata may contain only provider ID, external reference status, and redacted
values. Missing credentials must produce a blocked, atomic failure.

Tests use fake sentinel values only and verify recursive redaction and
audit-safe serialization. No real secret file or environment configuration is
part of this step.
