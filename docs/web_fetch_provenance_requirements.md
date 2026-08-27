# Web Fetch Provenance Requirements

A future web fetch adapter must record provenance whenever an operator captures
web content. Step 43 does not implement that adapter.

## Required Metadata

Future fetch metadata must include:

- source_id
- source_url
- requested_at
- fetched_at
- fetch_method
- operator_id or operator label
- request_headers policy
- response_status
- final_url
- redirect_chain
- content_type
- content_sha256
- content_length
- cache_artifact_id
- cache_path
- capture_notes
- fetch_warnings
- provenance_status
- evidence_status: not_evidence
- extraction_status: not_extracted

The metadata must be stored with the cached artifact and linked to the
registered Web Source.

## Hash And Content Preservation

The adapter must compute a content hash over the captured bytes. The cached
content path and hash must be stable enough for later validation to confirm
that candidate excerpts are verbatim from the cached Source content.

Redirects, final URL, content type, response status, warnings, and operator
notes must remain visible so later qualification can judge applicability and
source suitability.

## Non-evidence Boundary

Fetch metadata is not Evidence. HTML body content is Source content only. A
snippet is not Evidence. A URL is not Evidence.

Evidence Candidates may be created only by later deterministic extraction from
qualified cached Source content, and Evidence objects may be created only after
structured review and conversion.
