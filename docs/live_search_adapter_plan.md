# Disabled-by-default Live Search Adapter Plan

Step 48 is planning only. It does not implement live search, does not call
search engines, does not fetch URLs, and does not require API keys.

The future purpose of a live search adapter is to let an operator request
search result metadata for registered research work. The adapter remains
disabled by default because live search introduces network variability,
provider-specific behavior, ranking bias, legal/operator constraints, and
prompt injection risk in snippets or page titles.

Allowed future behavior:

- Live search may run only after an explicit operator command.
- Live search may run only after explicit configuration in a future gated step.
- No background search is allowed.
- Release checks must not run live search.
- Output may only be Search Result Candidates or candidate-only Web Source
  Candidate packets after validation.
- Every search run must be audited with search run metadata and operator label.
- Search output must preserve provenance metadata for later review.

Forbidden behavior:

- No direct Source creation.
- No direct Evidence creation.
- No Claim creation.
- No BOM creation.
- No search-to-BOM shortcut.
- No web snippet as Evidence.
- No process selection.
- No AI provider calls.

Search results are not Evidence. Snippets are not Evidence. URLs are not
Evidence. Rank is not authority. Provider output can help form candidates, but
it cannot create truth in the Evidence BOM object stores.

## Step 49 Boundary Skeleton

Step 49 implements only the disabled boundary described by this plan. Its
`try-live-search` command returns a structured blocked result and performs no
network or provider activity. Local mock JSON may be delegated to the existing
mock result adapter to create a candidate-only Web Source Candidate packet.
This does not enable live search and does not create downstream knowledge
objects.
