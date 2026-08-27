# Web Source Candidate Model

This document proposes a future packet shape. It is documentation only and does
not create Web Source Candidate packets.

```yaml
object_type: Web Source Candidate
candidate_id:
search_query:
result_title:
result_url:
result_snippet:
discovered_at:
discovery_method:
proposed_source_type:
target_device_context:
applicability_hint:
authority_hint:
risk_flags:
candidate_status:
qualification_required: true
cache_required: true
audit_required: true
notes:
```

Web Source Candidate is not Source. Search Result Candidate is not Evidence.
Snippet is not Evidence. URL alone is not Evidence. Source qualification is
required before Evidence creation.

The candidate packet may help an operator decide whether to register a Source,
but it must not bypass Source registration, Source qualification, cached
artifact capture, extraction, Evidence candidate validation, Claim candidate
validation, structured review, or Audit Trail requirements.
