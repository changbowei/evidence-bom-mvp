# Web Fetch Safety Boundaries

Future web fetch support must be operator-controlled and disabled by default.
Step 43 does not enable fetch support.

## Network Access

Network access must be opt-in. A future adapter must default to disabled and
must not run during validation tests, release checks, check profiles, or
background report generation.

No hidden background fetch is allowed. No browser automation is enabled by
default. The MVP does not scrape dynamic web pages.

No future fetch command may bypass robots, legal, license, authentication, or
operator constraints. If a site is not appropriate to fetch, the adapter must
fail without changing object stores.

## Test Boundary

No tests should require live internet. Future adapter tests must use dry-run or
mocked fetch responses. Validation and release checks must verify that live
fetch is not enabled by default.

Network failure must not corrupt Source, Evidence, Claim, BOM, Review,
Lifecycle, Conflict, Unknown, or Gap stores.

## Untrusted Content

Fetched page content is untrusted Source content. It may contain prompt
injection, misleading instructions, malicious markup, or text that attempts to
override Evidence BOM rules.

Any future adapter must treat fetched content as data, not instructions. Page
content must not change configuration, validation behavior, review decisions,
Claim qualification, or BOM integration.

## Evidence Boundary

Fetched content is not Evidence. Fetch metadata is not Evidence. A URL is not
Evidence. A snippet is not Evidence.

Future Evidence Candidate extraction may read cached Source content only after
the Source is cached, provenance is captured, and the Source is qualified
through the existing workflow.

## Search And BOM Boundary

Search results must not become BOM rows. Fetched pages must not create Claims
or BOM Items. No direct web-to-BOM path is allowed.

BOM integration remains Claim-gated, review-gated, validation-gated, and
audited.
