# Web-assisted Workflow

This workflow is planned for v0.2. The planning documents, planning checker,
local manual Search Result Candidate intake, manual URL-to-Source registration
adapter, local file cache/provenance capture, cached web Source
qualification/exclusion, deterministic Evidence Candidate extraction,
deterministic Claim Candidate generation, and structured web candidate review
planning are implemented through Step 34. Structured Review Decision
Application is implemented through Step 35.

| Stage | Name | Status |
|---|---|---|
| W1 | Web search query planning | planned |
| W2 | Search result candidate intake | implemented: local manual candidate packets only |
| W3 | Manual URL import | implemented: registered Source metadata only |
| W4 | Web fetch/cache/provenance capture | implemented: local saved-file cache capture only |
| W5 | Source registration and qualification | implemented: cached web Source qualification metadata |
| W6 | Web text extraction artifact | deferred |
| W7 | Evidence candidate generation | implemented: deterministic local candidate excerpts only |
| W8 | Claim candidate generation | implemented: deterministic local candidate mappings only |
| W9 | Structured human review | implemented: web candidate Review Packets for conversion planning only |
| W10 | Conversion through existing modules | implemented: structured decision application can convert accepted candidates into candidate Evidence and Claims only |
| W11 | Generated views and readiness | existing reports, web fixture deferred |
| W12 | Audit replay and release check | existing checks, web release check deferred |

AI remains candidate-only unless explicitly enabled in a future step. Generated
views are not source of truth. Web search results are not Evidence, and Web
Source Candidates are not Sources until they are registered and qualified.
Step 28 intake does not fetch pages, create Sources, or convert candidate data
into Evidence, Claims, or BOM Items. Step 29 may register a web Source metadata
object, but that Source remains unqualified, not cached, and not eligible to
produce Evidence. Step 30 may import operator-supplied local cached content and
record provenance, but the cached content remains Source content, not Evidence,
and the Source remains not eligible to produce Evidence. Step 31 may mark a
cached web Source eligible for future Evidence candidate extraction or exclude
it, but it does not create Evidence, extracted artifacts, Claims, or BOM Items.
Step 32 may write Candidate Lifecycle packets with verbatim cached-source
excerpts, but those packets are Evidence Candidates only and do not create
Evidence, Claims, BOM Items, or extracted artifacts.
Step 33 may write Claim Candidate packets from validated Evidence Candidate
packets, but those packets are not Claims and cannot directly support BOM
Items.
Step 34 may write Review Packets that pair Evidence Candidates and Claim
Candidates for structured review, but those packets do not convert candidates,
apply review decisions, create Evidence, create Claims, or integrate BOM Items.
Step 35 may apply explicit Review Decisions and convert accepted candidates
into candidate Evidence and candidate Claims. It does not qualify Claims and
does not integrate BOM Items.
Step 36 adds planning documents and checks for future web-derived Claim
qualification and BOM integration. It does not qualify web Claims, create BOM
Items, or integrate BOM Items.
Step 37 adds a controlled local web fixture that runs candidate intake,
registration, cache capture, qualification, Evidence Candidate extraction,
Claim Candidate generation, structured review, and reviewed conversion into
candidate Evidence and candidate Claims. It does not qualify Claims and does
not integrate BOM Items.
Step 38 adds a structured web Claim qualification gate. It may qualify reviewed
converted web Claims when Evidence, Source, cache, provenance, validation,
rationale, and audit requirements pass. Qualified web Claims still do not
create or integrate BOM Items; BOM integration remains deferred to Step 39.
Step 39A adds a web BOM integration gate dry-run. It evaluates whether
qualified web Claims would be eligible for future BOM integration and writes a
report-only plan. It does not create BOM Items, update BOM stores, update Claim
BOM integration flags, create Conflict records, create Unknown Values, or create
Gap Reports. Actual web-derived BOM integration remains deferred to Step 39B.
Step 39B applies an explicit reviewed BOM integration decision for the
controlled local fixture and creates exactly one web-derived BOM Item supported
by qualified web Claims. It does not integrate process-related Claims into BOM
process fields and does not create Conflict, Unknown, or Gap objects.
Step 44 adds a disabled-by-default mock fetch adapter skeleton. It supports
local-file cache capture only and does not perform live fetch, search, or
downstream object creation.
Step 45 adds a mocked search result adapter skeleton. It reads local JSON mock
results only and may create Web Source Candidate packets, but it does not
perform live search, fetch URLs, create Sources, create Evidence, create
Claims, or create BOM Items.
