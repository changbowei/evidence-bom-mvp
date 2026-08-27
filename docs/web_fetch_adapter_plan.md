# Web Fetch Adapter Plan

Step 43 defines the future shape of a web fetch adapter. It is planning and
safety design only. It does not implement fetching, search, provider calls, or
new knowledge objects. Step 44 adds only a disabled-by-default mock/local-file
adapter skeleton; live URL fetching remains unimplemented.

## Purpose

A future adapter may help an operator capture webpage content for a registered
Web Source. The adapter would replace the current manual saved-file handoff
with an explicit operator-controlled fetch command, while preserving the same
Evidence BOM separation:

```text
registered Web Source
-> cached Source content
-> provenance metadata
-> later Source qualification
-> later Evidence Candidate extraction
-> later Claim Candidate generation
-> later structured review
-> later conversion
-> later Claim qualification
-> later BOM integration
```

Fetching a webpage only creates cached Source content. It does not create
Evidence, Claims, or BOM Items.

## Disabled By Default

The future adapter must remain disabled by default. No validation command,
release check, test run, profile command, or background task may fetch URLs
implicitly.

The adapter may run only after an explicit operator command in a future step.
That command must name the registered Web Source and must make network access
visibly opt-in.

No environment variable may silently enable fetch behavior.

## Allowed Future Behavior

The future adapter may:

- fetch only after explicit operator command
- fetch only registered Web Sources
- write only web cache artifacts
- record capture metadata and content hash
- preserve provenance for the request and response
- keep fetched content as Source content only
- leave Evidence, Claim, and BOM creation to later existing workflows
- provide dry-run behavior that reports what would be fetched without network
  access
- provide mocked-fetch tests that do not require live internet
- in Step 44, read only an operator-supplied local file and pass it to existing
  cache/provenance capture

## Forbidden Behavior

The future adapter must not:

- perform automatic search
- no automatic search may run as part of fetch
- fetch unregistered URLs as a side effect of validation
- create Evidence automatically
- create Claims automatically
- no Claim creation may happen during fetch
- create BOM Items automatically
- no BOM creation may happen during fetch
- create one-shot prompt-to-BOM output
- select or recommend manufacturing process
- call AI providers
- bypass Source qualification, validation, structured review, or audit
- treat URL, snippet, metadata, HTML, or page text as Evidence by itself

## Planned Output Boundary

The only future runtime output of a fetch command should be a cached web
artifact and provenance metadata under the existing cache path. The Source may
receive cache metadata, but downstream candidate extraction remains separate.

Generated views remain summaries and are not source of truth.
