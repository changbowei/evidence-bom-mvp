# Live Search Provider Contract

The provider-neutral contract separates future transport from Evidence BOM
stores. It validates operator-attributed search requests, normalizes raw
provider results, hashes redacted provider metadata, and emits a Search Result
Candidate payload only.

Every normalized result records provider/search provenance and mandatory
boundaries: not Evidence, not Source, candidate status, qualification/cache/
audit required, rank not authority, snippet not Evidence, and URL not Evidence.
Provider-specific fields cannot bypass normalization.

The offline fake provider demonstrates normalization, unsafe-URL rejection,
and deterministic duplicate flagging. It stops before Web Source Candidate
intake and writes no knowledge objects.
