# Web Device 001 Candidate Conversion

Codex Step 37 adds a controlled local web fixture for candidate conversion.

The fixture content is supplied in the repository as a saved text file. The
runner does not fetch webpages, search the web, call external APIs, or use a
real AI provider.

The fixture exercises this path:

```text
Web Source Candidate
-> registered Web Source metadata
-> local web cache artifact
-> Web Source qualification
-> Web Evidence Candidate packet
-> Web Claim Candidate packet
-> Web Candidate Review Packet
-> Review Decision
-> Review Application
-> converted Evidence objects
-> converted Claim objects
```

Converted Evidence preserves the web Source id, cache artifact id, source
location, content hash, verbatim excerpt, conversion source, and Review
Decision id.

Converted Claims reference converted Evidence object ids. They do not reference
Evidence Candidate ids as supporting Evidence.

Converted Claims remain unqualified during the Step 37 conversion fixture. Step
38 may later qualify those reviewed converted Claims through a structured gate,
but qualification still does not create BOM Items. BOM integration remains
deferred to a later deterministic, reviewed, validated, and audited workflow
step.

Source-explicit process-related wording may convert only as a normal Claim with
the existing safe process-boundary metadata. It does not create process
selection, process recommendation, process entity, or manufacturing feasibility
data.

Run the controlled fixture:

```bash
python -m scripts.run_web_device_001_candidate_conversion --root .
```

The fixture report is written to:

- `views/web_device_001_candidate_conversion_report.json`
- `views/web_device_001_candidate_conversion_report.md`

After Step 38, rerunning the fixture may observe gate-qualified converted web
Claims from a prior qualification decision. That remains acceptable only when
the qualification gate metadata is present and no BOM integration was
performed.
