# Live Search Disabled-by-default Policy

Default mode: disabled.

No config file is required for disabled mode. No environment variable may
silently enable live search. No API keys are required in baseline operation.
No tests require live internet. Release checks must not run live search.

Live search may only be enabled by a future explicit operator command and a
future gated implementation step. A failed search must not mutate knowledge
stores. Search output is candidate-only and may become Search Result
Candidates or candidate-only Web Source Candidate packets after validation.

The future adapter must support dry-run and mock mode before any live provider
is considered. Network access, provider configuration, search query execution,
and result persistence must be separately reviewed and audited.

Forbidden in the baseline:

- Background search.
- Live-search commands in release checks.
- API-key requirements.
- Direct Source creation from search results.
- Direct Evidence creation from search results.
- Claim creation from search results.
- BOM creation from search results.
- Treating snippets, URLs, or rank as Evidence or authority.

Step 49 enforces this policy in executable form. The live-shaped command is a
blocked boundary check with a non-success exit status. Mock mode remains local
file input only and delegates exclusively to candidate intake.
