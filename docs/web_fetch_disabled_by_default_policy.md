# Web Fetch Disabled-by-default Policy

This policy defines how a future web fetch adapter must remain disabled until
an operator explicitly chooses to run it. Step 43 is planning only and does not
add runtime network code.

## Default Mode

Default mode is disabled. No command should perform live network fetch unless a
future explicit CLI flag or explicit fetch subcommand is used. Step 44 supports
only mock/local-file fetch.

No environment variable should silently enable fetch behavior. Configuration
may record policy, but it must not turn on network access as a hidden side
effect.

## Test Policy

No tests should require live internet. Future tests must use dry-run mode,
local fixtures, or mocked fetch responses. Release checks must continue to
pass with network disabled.

## Failure Policy

Network failures must not corrupt object stores. A failed fetch must not write
partial Source, Evidence, Claim, BOM, Review, Lifecycle, Conflict, Unknown, or
Gap objects. If any cache artifact is written in a future step, it must include
complete provenance metadata and hash validation.

## Cache-only Policy

Fetched content must be cache-only. Fetching must not create Evidence, Claims,
or BOM Items. Fetching must not qualify Claims. Fetching must not integrate
BOM Items.

No Claim creation may happen during fetch. No BOM creation may happen during
fetch. No automatic search may run during fetch.

Future downstream work must continue through Source qualification, Evidence
Candidate extraction, Claim Candidate generation, structured review,
conversion, Claim qualification, and BOM integration gates.

## Dry-run And Mock Policy

A future adapter must have dry-run behavior that performs no network access and
reports the registered Source that would be fetched.

A future adapter must have mocked-fetch tests that prove network disabled
state, provenance metadata requirements, prompt injection treatment, and
cache-only behavior without live internet.

Step 44 implements that mocked-fetch skeleton. Mock fetch reads a local file,
creates cache/provenance artifacts, and keeps Evidence, Claim, and BOM creation
disabled.
