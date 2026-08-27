# Web v0.2 Step Plan

## Step 28 - Web Source Candidate Intake Pack

Purpose: define and implement local packets for search result candidates and
web source candidates.

Allowed writes: docs, tests, candidate packet validation helpers, candidate
packets under `stores/lifecycle/`, intake reports, and append-only audit events.

Forbidden actions: network search, Source creation, Evidence creation, Claim
creation, BOM Item creation, real provider calls.

Expected tests: candidate packet validation, boundary language checks, no
knowledge-store mutation.

Guardrails: search results are not Evidence; Web Source Candidate is not
Source; candidate intake does not fetch page content.

## Step 29 - Manual URL Import and Web Source Registry Adapter

Purpose: implement a local adapter that registers a validated URL candidate as
a Source metadata object.

Allowed writes: Source metadata objects under `stores/source/`, metadata stubs
under `sources/`, adapter reports, tests, docs, and append-only audit events.

Forbidden actions: fetching URL content, qualifying Sources automatically,
creating Evidence or Claims.

Expected tests: candidate-to-Source registration, pending cache status,
Evidence boundary validation, and audit requirements.

Guardrails: URL alone is not Evidence; snippet metadata is not Evidence; cache
capture and qualification are required before Evidence production.

## Step 30 - Web Cache and Provenance Capture

Purpose: capture cached web content from an operator-supplied local file and
record provenance metadata.

Allowed writes: `sources/web_cache/*.txt`, `sources/web_cache/*.json`,
registered web Source cache metadata updates, cache provenance reports, tests,
docs, and append-only audit events.

Forbidden actions: hidden network calls, live web search or fetching,
unqualified Evidence creation, extracted artifact creation, Claim creation,
BOM Item creation, and web content as BOM truth.

Expected tests: local file cache import, hash/provenance metadata validation,
Source cache metadata update, Source remains not evidence eligible, no direct
Evidence, Claim, or BOM creation.

Guardrails: cached page content is Source material, not Evidence by itself.
Evidence extraction and Source qualification remain later steps.

## Step 31 - Web Source Qualification Workflow

Purpose: qualify or exclude registered cached web Sources for future Evidence
candidate extraction.

Allowed writes: web Source qualification metadata updates under
`stores/source/`, qualification reports, tests, docs, and append-only audit
events.

Forbidden actions: automatic acceptance based on search rank, silent authority
assumptions, extraction, Evidence object creation, Evidence candidate creation,
Claim creation, BOM Item creation, and direct Evidence creation from
unqualified Source.

Expected tests: cached-source eligibility, rationale required, qualified and
excluded web Source states, candidate eligibility only after qualification, no
downstream object creation.

Guardrails: unqualified Source cannot produce Evidence candidates. Qualified
cached web Source content is still Source content, not Evidence.

## Step 32 - Web Evidence Candidate Extraction

Purpose: create deterministic candidate excerpts from qualified cached web artifacts.

Allowed writes: web Evidence Candidate packets under `stores/lifecycle/`,
`views/web_evidence_candidate_report.json`,
`views/web_evidence_candidate_report.md`, tests, docs, and append-only audit
events.

Forbidden actions: confirmed Evidence creation, Claim creation, BOM Item
creation, extracted artifact creation, web fetching, AI calls, inference, or
downstream object mutation.

Expected tests: Source location required, verbatim excerpt required, cached
content hash must match, candidate-only packet validation, no downstream object
creation, and audit required.

Guardrails: Evidence candidates are not Evidence objects, cached Source content
is not Evidence, and candidates cannot directly support BOM Items.

## Step 33 - Web Claim Candidate Generation

Purpose: propose Claim candidates from validated Evidence candidates using
deterministic explicit-text mappings.

Allowed writes: web Claim Candidate packets under `stores/lifecycle/`,
`views/web_claim_candidate_report.json`,
`views/web_claim_candidate_report.md`, tests, docs, and append-only audit
events.

Forbidden actions: accepted or qualified Claim creation, Evidence object
creation, BOM Item integration, summary-as-Claim, web fetching, AI calls,
inference, or downstream object mutation.

Expected tests: explicit item, material, and source-explicit process-related
mapping; Evidence Candidate refs only; no Evidence object support shortcut; no
direct BOM support; process boundary risk flag; no downstream object creation.

Guardrails: Claim candidates are not Claim objects. Evidence Candidates are
not Evidence. Claim candidates must later pass existing Claim validation,
structured review, and conversion.

## Step 34 - Structured Review and Candidate Conversion Planning

Purpose: gather web Evidence Candidates and Claim Candidates into structured
review packets and explicit conversion plans.

Allowed writes: web candidate Review Packets under `stores/review/`, review
planning reports, docs, tests, and append-only audit events.

Forbidden actions: applying review decisions, Evidence object creation, Claim
object creation, BOM Item integration, free-text-only review, direct BOM row
editing, conflict deletion, web fetching, AI calls, and downstream object
mutation.

Expected tests: candidate pairing, excerpt/source-location preservation,
conversion remains blocked, BOM integration remains blocked, process boundary
risk review, no downstream object creation, and audit required.

Guardrails: review packets are not conversion; structured decisions are
required before any candidate can affect knowledge state.

## Step 35 - Structured Review Decision Application for Web Candidates

Purpose: apply explicit structured Review Decisions to web Evidence and Claim
Candidates and convert accepted candidates into candidate Evidence and candidate
Claim objects.

Allowed writes: web candidate Review Decisions and Review Applications under
`stores/review/`, reviewed `evidence_web_*` Evidence objects,
reviewed `claim_web_*` Claim objects, application reports, tests, docs, and
append-only audit events.

Forbidden actions: live web search, live web fetch, BOM Item creation, BOM
integration, Claim qualification, Conflict resolution, Unknown closure, real
provider calls, official complete BOM claims, and process-boundary crossing.

Expected tests: decision validation, accepted candidate conversion, rejected and
deferred candidate non-conversion, converted Claims reference converted Evidence
objects, no BOM objects, no extracted artifacts, and audit required.

Guardrails: Review Decision Application is conversion-only. Converted Claims are
not BOM-ready truth and cannot directly support BOM Items.

## Step 36 - Web-derived Claim Qualification and BOM Integration Planning

Purpose: define and validate future boundaries for qualifying reviewed
web-derived Claims and later integrating qualified Claims into BOM Items.

Allowed writes: planning docs, planning checker, tests, planning reports, and
append-only audit.

Forbidden actions: qualifying web-derived Claims, creating BOM Items, BOM
integration, Conflict creation from web content, Unknown or Gap creation from
web content, web fetching, real provider calls, and final BOM output.

Expected tests: converted web Claim is not automatically qualified, qualified
web Claim is not automatically integrated into BOM, no candidate-to-BOM, no
Evidence-to-BOM, no unqualified Claim-to-BOM, material uncertainty remains
explicit, material conflicts preserve Claims, no material grade inference, and
process boundary checks.

Guardrails: future web BOM integration remains Claim-gated, validation-gated,
review-capable, audited, and process-boundary safe.

## Step 37 - Controlled Web Candidate Conversion Fixture

Purpose: run a controlled local fixture through web candidate intake,
registered Source metadata, local cache capture, Source qualification,
Evidence Candidate extraction, Claim Candidate generation, structured review,
and reviewed conversion into candidate Evidence and candidate Claims.

Allowed writes: controlled fixture files, reviewed web Evidence objects,
reviewed web Claim objects with non-qualified status, web candidate lifecycle
packets, web review decision/application records, fixture reports, docs, tests,
and append-only audit.

Forbidden actions: live web search, live web fetch, Claim qualification, BOM
Item creation, BOM integration, Conflict creation from web content, Unknown or
Gap creation from web content, real provider calls, official complete BOM
claims, and process-boundary crossing.

Expected tests: fixture object creation, converted Evidence traceability,
converted Claim support links to real Evidence objects, material Claim value
preservation, source-explicit process-related Claim boundary preservation, no
web BOM objects, no Claim qualification, no extracted artifacts, and all web
pipeline checks still passing.

Guardrails: controlled web conversion proves candidate-to-Evidence and
candidate-to-Claim conversion only. Converted Claims remain unqualified and are
not BOM integration inputs.

## Step 37.1 - Test Runtime and Audit Hygiene

Purpose: add local check profiles so daily development can run targeted checks
while release-grade checks remain available and authoritative.

Allowed writes: check profile wrapper, profile reports, documentation, tests,
and append-only audit events for profile report generation.

Forbidden actions: object schema changes, validator weakening, audit deletion,
live web fetch, real provider calls, API/UI/database creation, BOM integration,
Claim qualification, and one-shot prompt-to-BOM behavior.

Expected tests: fast, web, and release profile structure; profile report
creation; documentation coverage; no direct Source/Evidence/Claim/BOM creation;
no audit deletion; and key existing checks still passing.

Guardrails: check profiles organize local workflow only. They do not change MVP
semantics, and release checks remain the step acceptance gate.

## Step 38 - Web-derived Claim Qualification Gate

Purpose: qualify reviewed, converted web-derived Claims only after a structured
qualification decision validates Evidence, Source, cache, provenance, review,
rationale, and audit traceability.

Allowed writes: web Claim qualification decisions and applications under
`stores/review/`, qualification metadata updates on `claim_web_*` Claim
objects, qualification gate reports, tests, docs, and append-only audit events.

Forbidden actions: live web search, live web fetch, Evidence or Claim
candidate conversion, BOM Item creation, BOM integration, Conflict creation,
Unknown or Gap creation, real provider calls, API/UI/database creation, and
one-shot prompt-to-BOM behavior.

Expected tests: eligibility checks, decision validation, accepted Claim
qualification, rejected/deferred non-qualification, process-boundary
restriction, no BOM objects, no Conflict/Unknown/Gap objects, audit events, and
all existing web checks still passing.

Guardrails: a qualified web Claim is not automatically integrated into BOM.
Process-related web Claims may qualify only as normal source-explicit Claims
and remain ineligible for BOM integration.

## Step 39A - Web-derived BOM Integration Gate Dry-run

Purpose: evaluate whether gate-qualified web-derived Claims would be eligible
for future BOM integration and produce a dry-run plan.

Allowed writes: dry-run gate script, tests, documentation, gate reports under
`views/`, and append-only audit events.

Forbidden actions: BOM Item creation, BOM store updates, Claim BOM integration
flag mutation, Conflict creation, Unknown or Gap creation, live web fetch, live
web search, real provider calls, API/UI/database creation, and one-shot
prompt-to-BOM behavior.

Expected tests: qualified item and material Claim eligibility, process-related
Claim exclusion, material dry-run support, no direct Evidence-to-BOM support,
no Evidence Candidate support, no BOM object creation, no Claim/Evidence store
mutation, and all web checks still passing.

Guardrails: dry-run eligibility is not integration. Actual web-derived BOM
integration remains deferred to Step 39B.

## Step 39B - Controlled Web BOM Integration Fixture

Purpose: apply a controlled reviewed BOM integration decision and create the
first web-derived BOM Item from qualified item and material Claims.

Allowed writes: web BOM integration decision/application records under
`stores/review/`, one controlled BOM Item under `stores/bom/`, Claim
integration metadata updates for eligible Claims, application reports, tests,
docs, regenerated generated views, and append-only audit events.

Forbidden actions: live web search, live web fetch, direct Evidence-to-BOM
support, candidate-to-BOM support, process-related Claim mapping into BOM
process fields, Conflict creation, Unknown or Gap creation, real provider
calls, API/UI/database creation, and one-shot prompt-to-BOM behavior.

Expected tests: explicit decision validation, controlled BOM Item creation,
Claim-only BOM support, material_known ABS from material Claim support,
process-related Claim exclusion, generated view rendering, no Conflict/Unknown
/ Gap creation, no network patterns, and all web/release checks still passing.

Guardrails: controlled web BOM integration remains Claim-gated,
decision-gated, audited, and process-boundary safe.

## Step 40 - Manual Web-assisted E2E Demo Closure

Purpose: verify the controlled manual web-assisted path from Web Source
Candidate through reviewed conversion, Claim qualification, controlled BOM
integration, and generated Evidence BOM view.

Allowed writes: closure checker script, tests, documentation, closure reports
under `views/`, status documentation, and append-only audit events.

Forbidden actions: rebuilding fixture objects, live web search, live web fetch,
external provider calls, direct Evidence-to-BOM support, candidate-to-BOM
support, new Conflict/Unknown/Gap creation, process-related Claim mapping into
BOM process fields, API/UI/database creation, and one-shot prompt-to-BOM
behavior.

Expected tests: deterministic chain checks, missing-link failures, generated
view verification, process/material boundary failures, knowledge-store
non-mutation, profile checks, release checks, and Audit Replay.

Guardrails: Step 40 is closure-only. It checks traceability and generated-view
usability without changing Source, Evidence, Claim, BOM, Review, Lifecycle, or
uncertainty stores.

## Step 41 - Web-assisted v0.2 Release Check

Purpose: verify release readiness for the controlled manual web-assisted v0.2
baseline and write v0.2 release notes.

Allowed writes: v0.2 release checker script, tests, release-check
documentation, release notes, generated v0.2 release reports under `views/`,
status documentation, command/usage documentation, and append-only audit
events.

Forbidden actions: creating or rebuilding web fixture knowledge objects, live
web search, live web fetch, external provider calls, new BOM shortcuts, direct
Evidence-to-BOM support, candidate-to-BOM support, process-related Claim
mapping into BOM process fields, API/UI/database creation, and one-shot
prompt-to-BOM behavior.

Expected tests: v0.1 baseline verification, manual web E2E closure
verification, controlled web BOM Item checks, material_known ABS rendering,
traceability chain checks, runtime/provider boundary failures, store
non-mutation, check profile compatibility, and full test discovery.

Guardrails: Step 41 is release-readiness verification. It proves the
controlled manual web-assisted baseline is traceable, audited, and bounded; it
does not enable real web research or provider extraction.

## Step 42 - Test Runtime Optimization and Audit Hygiene v2

Purpose: improve daily development runtime visibility after the web-assisted
v0.2 baseline by adding an acceptance profile, runtime-summary profile, and
inspection-only runtime profiler.

Allowed writes: check profile updates, runtime profiler script, runtime
profile reports under `views/`, documentation, tests, status documentation,
and append-only audit events for profile report generation.

Forbidden actions: validator weakening, audit deletion, audit compaction,
knowledge object schema changes, Source/Evidence/Claim/BOM mutation, live web
search, live web fetch, real provider calls, API/UI/database creation, and
one-shot prompt-to-BOM behavior.

Expected tests: fast, web, acceptance, runtime-summary, runtime profile report
creation, audit non-deletion, knowledge-store non-mutation, documentation
references, policy validation, deterministic validation, manual web closure,
web v0.2 release check, and existing tests.

Guardrails: runtime optimization changes orchestration and visibility only.
Release checks remain authoritative, audit remains append-only, and full test
discovery remains required for release tagging or broad shared-module changes.

## Step 43 - Disabled-by-default Web Fetch Adapter Planning

Purpose: define safety requirements for a future web fetch adapter without
implementing live URL fetching.

Allowed writes: fetch adapter planning docs, planning checker, planning
reports under `views/`, tests, command/usage/status documentation, and
append-only audit events.

Forbidden actions: runtime fetch implementation, live web search, hidden
background network access, real provider calls, API/UI/database creation,
Source/Evidence/Claim/BOM/Review/Lifecycle mutation, direct web-to-BOM
shortcuts, and one-shot prompt-to-BOM behavior.

Expected tests: required fetch planning docs, disabled-by-default language,
explicit operator control, cache-only behavior, provenance metadata, prompt
injection risk, no live internet tests, runtime marker rejection, baseline
profile checks, v0.2 release check, policy validation, deterministic
validation, and Audit Replay.

Guardrails: future fetch may only create cached Source content after explicit
operator action. Fetched content remains untrusted Source content, not
Evidence, Claims, or BOM Items.

## Step 44 - Mocked Web Fetch Adapter Skeleton

Purpose: add a disabled-by-default adapter skeleton that supports mock/local
file transport only.

Allowed writes: adapter script, tests, documentation, adapter reports under
`views/`, cache/provenance artifacts only when mock-fetch is explicitly run,
Source cache metadata updates through existing cache/provenance behavior, and
append-only audit events.

Forbidden actions: live URL fetching, web search, network access, external
provider calls, Evidence creation, Claim creation, BOM Item creation, extracted
artifact creation, API/UI/database creation, and one-shot prompt-to-BOM
behavior.

Expected tests: disabled live mode, network disabled state, mock-file request
validation, cache artifact creation from local file, Source cache metadata
update, no downstream object creation, runtime marker rejection, and existing
v0.2 checks still passing.

Guardrails: mock fetch creates cached Source content only. Cached content is
not Evidence and cannot bypass Source qualification, Evidence Candidate
extraction, review, Claim qualification, or BOM integration gates.

## Step 45 - Mocked Search Result Adapter Skeleton

Purpose: add a disabled-by-default adapter skeleton that accepts local/mock
search result JSON and converts valid results into Web Source Candidate packets.

Allowed writes: adapter script, tests, documentation, local fixture files,
adapter reports under `views/`, candidate-only lifecycle packets when the
create-source-candidates command is explicitly run, and append-only audit
events.

Forbidden actions: live search, search engine calls, URL fetching, external
provider calls, API key requirements, Source creation, Evidence creation, Claim
creation, BOM Item creation, Conflict/Unknown/Gap/Review creation, API/UI/
database creation, and one-shot prompt-to-BOM behavior.

Expected tests: local mock payload validation, live search and network disabled
state, snippet/URL non-evidence boundaries, candidate-only packet conversion,
no downstream object creation, runtime marker rejection, and existing web/v0.2
checks still passing.

Guardrails: search results, snippets, and URLs are not Evidence. The only
runtime output is a Web Source Candidate packet for later registration,
cache/provenance, qualification, candidate extraction, review, conversion, and
gated BOM integration.

## Step 46 - Mocked Search-to-Source-Candidate Demo Closure

Purpose: close the local mocked search-result adapter path by verifying that a
mock search payload can produce only a Web Source Candidate packet and no
downstream knowledge objects.

Allowed writes: closure checker script, tests, documentation, closure reports
under `views/`, the deterministic candidate-only lifecycle packet if it is
missing, and append-only audit events.

Forbidden actions: live search, search engine calls, URL fetching, external
provider calls, API key requirements, Source creation, Evidence creation, Claim
creation, BOM Item creation, Conflict/Unknown/Gap/Review creation, API/UI/
database creation, and one-shot prompt-to-BOM behavior.

Expected tests: valid fixture closure, candidate-only packet checks,
snippet/URL non-evidence boundaries, runtime disabled checks, downstream store
non-mutation, and existing web/v0.2 checks still passing.

Guardrails: Search Result Candidates are not Evidence. Search result snippets
and URLs are not Evidence. The only permitted object output remains a Web
Source Candidate packet for later separated workflows.

## Step 47 - Mock Search Candidate Release Check

Purpose: add a release-style check for the mocked search result adapter
baseline and candidate-only packet.

Allowed writes: release checker script, tests, documentation, release notes,
release reports under `views/`, status/command/usage documentation, and
append-only audit events.

Forbidden actions: live search, search engine calls, URL fetching, external
provider calls, API key requirements, Source creation, Evidence creation, Claim
creation, BOM Item creation, Conflict/Unknown/Gap/Review creation, API/UI/
database creation, and one-shot prompt-to-BOM behavior.

Expected tests: fixture existence, adapter report pass, closure report pass,
candidate packet boundaries, no downstream mock-search objects, live/network
disabled checks, v0.2 baseline stability, release recommendation, and existing
web checks still passing.

Guardrails: mock search support is a candidate-intake extension only. Search
results, snippets, and URLs are not Evidence, and the packet cannot bypass
Source registration or downstream gated workflows.

## Step 48 - Disabled-by-default Live Search Adapter Planning

Purpose: create a planning pack and checker for a future live search adapter
without implementing live search.

Allowed writes: live search planning docs, planning checker script, tests,
planning report under `views/`, status/command/usage documentation, and one
append-only audit event for the planning check.

Forbidden actions: live search, search engine calls, URL fetching, external
provider calls, API key requirements, Source creation, Evidence creation, Claim
creation, BOM Item creation, Conflict/Unknown/Gap/Review/Lifecycle creation,
API/UI/database creation, and one-shot prompt-to-BOM behavior.

Expected tests: required docs exist, disabled-by-default language is present,
background/release live search remains forbidden, snippets/URLs/rank do not
become Evidence or authority, provenance metadata is required, no network or
search API runtime appears, mock search release still passes, web v0.2 release
still passes, and fast/web/acceptance profiles still pass.

Guardrails: future live search is operator-controlled and candidate-only.
Search results are not Evidence. Snippets are not Evidence. URLs are not
Evidence. Rank is not authority. Search results must never directly create
Source, Evidence, Claim, or BOM objects.

## Step 49 - Disabled Live Search Adapter Skeleton

Purpose: add an executable live search boundary whose live path always returns
a structured blocked result, while permitting explicit local mock delegation
to the existing candidate-only search result adapter.

Allowed writes: adapter script, tests, documentation, generated adapter reports
under `views/`, candidate-only lifecycle packets when mock mode is explicitly
run, and append-only audit events.

Forbidden actions: live search, search engine or provider calls, URL fetching,
network enable flags, credential requirements, Source/Evidence/Claim/BOM/
Conflict/Unknown/Gap/Review creation, and one-shot prompt-to-BOM behavior.

Expected tests: disabled config, blocked live execution, request boundary
validation, local mock delegation, zero downstream object creation, runtime
marker checks, planning/mock-search/v0.2 baseline compatibility, policy
validation, deterministic validation, and Audit Replay.

Guardrails: the live-shaped request is an in-memory blocked boundary object.
Only local mock payloads may produce candidate-only Web Source Candidate
packets through the existing adapter.

## Step 50 - Search Workflow CLI Demo

Purpose: provide a user-facing local walkthrough for mock search fixture
validation, candidate-only packet inspection or explicit creation, downstream
object exclusion, and informational manual next commands.

Allowed writes: CLI script, tests, documentation, generated demo reports,
candidate-only lifecycle packets when explicitly requested, and append-only
Audit Events.

Forbidden actions: live search, network access, URL fetch, provider calls,
credential requirements, automatic Source registration, automatic caching or
qualification, downstream Evidence/Claim/BOM/Conflict/Unknown/Gap/Review
creation, and one-shot prompt-to-BOM behavior.

Expected tests: read-only status, local fixture validation, existing packet
validation, explicit candidate packet creation, next-command non-execution,
zero downstream object creation, disabled runtime checks, policy validation,
deterministic validation, Audit Replay, and existing release/profile checks.

Guardrails: the walkthrough explains and validates stage separation. It never
executes downstream workflow commands automatically, and snippets and URLs
remain non-Evidence candidate metadata.

## Step 51 - Operator-guided Source Registration CLI

Purpose: inspect a candidate-only Web Source Candidate packet, require an
explicit candidate and Source ID, and gate registration on explicit operator
confirmation.

Allowed writes: CLI script, tests, documentation, generated registration
reports, one pending registered web Source and metadata stub only when the
confirmed command is explicitly invoked, and append-only Audit Events.

Forbidden actions: automatic rank-based selection, live search, URL fetch,
network or provider access, automatic cache/qualification/extraction, and
Evidence/Claim/BOM/Conflict/Unknown/Gap/Review creation.

Expected tests: read-only status/list/plan behavior, blocked unconfirmed
registration, tempfile-only confirmed registration, pending Source boundary,
zero downstream objects, disabled live adapters, policy validation,
deterministic validation, Audit Replay, and existing release checks.

Guardrails: Web Source Candidate is not Source, rank is not authority, and a
registered Source is still not Evidence. Every later stage remains a separate
operator action.

## Step 52 - Operator-guided Mock Fetch and Cache CLI Demo

Purpose: plan and explicitly confirm local-file cache/provenance capture for a
pending registered web Source without enabling live fetch or downstream work.

Allowed writes: CLI script, tests, documentation, generated cache reports,
paired web cache content/metadata and one Source cache metadata update only
when explicitly confirmed, and append-only Audit Events.

Forbidden actions: live fetch/search, network or provider access, automatic
Source qualification, Evidence/Claim candidate generation, and Evidence/Claim/
BOM/Conflict/Unknown/Gap/Review creation.

Expected tests: read-only status/plan behavior, blocked unconfirmed capture,
tempfile-only registration plus confirmed cache capture, provenance hash and
artifact validation, pending/non-evidence Source state, zero downstream
objects, policy validation, Audit Replay, and existing release checks.

Guardrails: cached content is Source content, not Evidence. Capture records
provenance but does not qualify the Source or execute any later stage.

## Step 53 - Operator-guided Source Qualification and Evidence Candidate CLI Pack

Purpose: require separate operator confirmations for cached web Source
qualification and deterministic, candidate-only excerpt extraction.

Allowed writes: two CLI modules, tests, documentation, generated reports,
Source qualification metadata after explicit confirmation, Evidence Candidate
lifecycle packets after a separate explicit confirmation, and append-only
Audit Events.

Forbidden actions: live search/fetch, network or provider access, automatic
qualification or extraction, formal Evidence creation, Claim Candidate or
Claim creation, BOM integration, and Conflict/Unknown/Gap/Review creation.

Expected tests: read-only plans, blocked unconfirmed actions, cached/provenance
eligibility, tempfile-only confirmed qualification and exclusion, verbatim
location-preserving candidates, hash validation, zero formal downstream
objects, policy validation, Audit Replay, and existing release checks.

Guardrails: cached Source content is not Evidence; qualification is not
extraction; Evidence Candidate is not Evidence. Every later stage remains an
explicit and separate operator action.

## Step 54 - Operator-guided Claim Candidate and Review Packet CLI Pack

Purpose: explicitly map validated Evidence Candidates into Claim Candidates,
then separately gather matching candidate packets into pending structured
review.

Allowed writes: two CLI modules, tests, documentation, generated reports,
Claim Candidate lifecycle packets after explicit confirmation, pending Review
Packets after separate explicit confirmation, and append-only Audit Events.

Forbidden actions: live search/fetch, provider access, formal Evidence or
Claim creation, automatic Review Packet generation, Review Decision or
Application creation, candidate conversion, Claim qualification, BOM
integration, and Conflict/Unknown/Gap creation.

Expected tests: read-only plans, blocked unconfirmed actions, deterministic
item/material/process candidate mapping, Evidence Candidate references,
process-risk preservation, pending review pairings, conversion/BOM blocking,
zero formal downstream objects, Audit Replay, and existing release profiles.

Guardrails: Claim Candidate is not Claim and Review Packet is not Review
Decision. Each stage requires its own operator confirmation, and every later
stage remains explicit.

## Step 55 - Operator-guided Review Decision and Candidate Conversion CLI Pack

Purpose: separately record structured candidate decisions and apply accepted
candidate conversions after a second explicit operator confirmation.

Allowed writes: two CLI modules, tests, documentation, generated reports,
confirmed Review Decisions and Applications, converted candidate Evidence and
unqualified candidate Claims, and append-only Audit Events.

Forbidden actions: live search/fetch, provider access, automatic conversion,
Claim qualification, BOM integration, BOM/Conflict/Unknown/Gap creation, and
process selection or recommendation.

Expected tests: read-only status/plans/templates, blocked unconfirmed actions,
accepted Evidence dependency checks, tempfile-only confirmed decision and
conversion, rejected/deferred non-creation, preserved Source Location and
hashes, unqualified converted Claims, process-boundary preservation, Audit
Replay, and existing release profiles.

Guardrails: Review Packet is not Review Decision and Review Decision is not
conversion. Formal Claims reference converted formal Evidence, and every
qualification or BOM stage remains separate.

## Step 56 - Operator-guided Claim Qualification and BOM Integration CLI Pack

Purpose: separately qualify reviewed converted web Claims and integrate an
operator-selected qualified item/material Claim set into one candidate BOM
Item after two further explicit confirmations.

Allowed writes: two CLI modules, tests, documentation, generated reports and
views, confirmed qualification/integration decisions and applications, Claim
metadata updates, one candidate BOM Item, and append-only Audit Events.

Forbidden actions: automatic qualification or integration, direct Evidence or
candidate support for BOM, process-field integration, material grade or
composition inference, live search/fetch, provider access, and unrelated
Conflict/Unknown/Gap changes.

Expected tests: traceability eligibility, blocked unconfirmed actions,
tempfile-only qualification and integration, Claim-only BOM support, explicit
material provenance, unknown grade/composition, process exclusion, generated
view rendering, Audit Replay, and existing release profiles.

Guardrails: converted Claim is not automatically qualified; qualified Claim is
not automatically integrated. Every semantic transition is separately
confirmed and audited.

## Step 57 - Operator-guided Mock Search-to-Evidence-BOM Demo Closure

Purpose: close the complete mock-search workflow through controlled BOM
integration in a temporary isolated workspace while proving every explicit
confirmation and traceability boundary.

Allowed root writes: the closure runner, tests, documentation, generated
closure reports, and at most one append-only report Audit Event per run.

Forbidden actions: persistent root demo knowledge objects, live search/fetch,
network or provider access, automatic stage chaining, direct Evidence-to-BOM
support, process-field integration, or treating generated views as truth.

Expected checks: twelve blocked unconfirmed actions with zero mutation, one
selected registered Source, local cache provenance, candidate and review stage
separation, reviewed conversion, explicit Claim qualification, one
Claim-supported BOM Item with known `ABS` material, process exclusion, full
traceability, generated-view rendering, and unchanged root knowledge stores.

## Step 58A - Operator Workflow Release Check

Purpose: release-gate the complete deterministic Step 50-57 operator workflow
as `operator-web-research-v0.3` while search, fetch, network, and provider paths
remain disabled.

The gate requires a passing Step 57 report, reruns the isolated demo, verifies
all explicit confirmations and object boundaries, scans root stores for leaked
demo objects, checks Claim-only BOM support and material/process boundaries,
and runs prior releases, profiles, policy validation, deterministic validation,
and Audit Replay in disposable copies.

The successful recommendation is
`ready_to_tag_operator_web_research_v0.3`. This recommendation does not certify
live internet research, automatic background work, or official complete BOM
truth.

## Step 58B+59 - Live Search Readiness And Disabled Provider Skeleton

Purpose: combine the real-search risk review with a provider-neutral contract,
disabled execution skeleton, explicit runtime/credential policies, non-fetching
URL safety, offline fake-provider tests, and a readiness gate.

The expected recommendation is **CONDITIONAL_GO**: architecture is ready for
one opt-in provider integration step, while provider execution, network access,
and all knowledge-store creation remain blocked. Provider output stops at a
Search Result Candidate payload; existing Web Source Candidate intake and all
downstream stages remain separate.
