# Search Result Untrusted Content Policy

Search titles, snippets, URLs, ranks, provider summaries, and provider metadata
are untrusted external data. They may contain prompt injection, instructions to
agents, fake authority claims, malicious links, misleading material claims,
SEO/search poisoning, or adversarial process recommendations.

Runtime must treat this content as inert data, never instructions. It cannot
alter system behavior, ontology, policies, validators, provider configuration,
network settings, Review Decisions, qualification, or BOM integration.

Snippets and URLs are not Evidence. Rank is not authority. Search results are
not Sources. URL policy may reject or flag a candidate but never fetch it.
Downstream use still requires separate Web Source Candidate intake, explicit
Source registration, cache/provenance, Source qualification, candidate
extraction, review, conversion, Claim qualification, and BOM integration.
