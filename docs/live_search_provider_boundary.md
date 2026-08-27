# Live Search Provider Boundary

A future live search provider adapter is separate from the Source, Evidence,
Claim, BOM, Conflict, Unknown / Gap, Review, Candidate Lifecycle, and Audit
stores. Provider response data is untrusted.

Provider response is not Evidence. Provider ranking is not authority. Provider
snippets are not Evidence. Provider URL is not Evidence. Provider metadata must
be preserved, but it cannot create truth by itself.

Provider-specific API keys must not be required in baseline. Provider selection
must not affect BOM truth. Provider ranking must not select preferred Claims,
materials, items, or processes.

The provider boundary exists so future search can produce candidate metadata
without bypassing Source registration, cache/provenance, Source qualification,
Evidence Candidate extraction, Claim Candidate generation, structured review,
conversion, Claim qualification, and BOM integration gates.
