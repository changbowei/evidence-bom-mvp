# Live Search Result Provenance Requirements

Provenance metadata is required for any future live search result. The metadata
is not Evidence; it is traceability for untrusted candidate input.

Required future fields:

- search_run_id
- search_query
- target_device_context
- operator_id or operator label
- requested_at
- search_provider
- provider_mode
- live_search_enabled
- network_access
- result_id
- rank
- result_title
- result_url
- result_snippet
- result_timestamp if available
- retrieval_notes
- provider_metadata_hash if available
- provenance_status
- evidence_status: not_evidence
- source_status: not_source
- qualification_required: true
- cache_required: true
- audit_required: true

Provenance metadata is not Evidence. Snippet is not Evidence. URL is not
Evidence. Rank is not authority. A search result is not Source until it is
registered later through the Web Source registration workflow.

Search result provenance must preserve enough context for review without
allowing search output to create Source, Evidence, Claim, or BOM objects
directly.
