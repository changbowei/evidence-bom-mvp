# AI Provider Planning Decision

Real AI provider integration is deferred after `mvp-v0.1`.

Current AI support is mock-only and candidate-only. Candidate packets may
suggest Evidence candidates, Claim candidates, material Claim candidates, or
Conflict candidates, but they do not directly create confirmed Evidence,
confirmed Claims, BOM Items, or final BOM output.

Before any real provider is enabled, the system must preserve:

- candidate-only behavior
- no direct BOM writes
- no direct confirmed Evidence or Claim writes
- no manufacturing process selection
- deterministic validation before conversion
- structured Human Review for risky candidates
- append-only Audit Trail for all candidate generation
- Source -> Evidence -> Claim -> BOM Item separation
- generated views as non-truth summaries

Recommended next paths:

A. add more fixtures and negative regression cases

B. improve CLI usability, packaging, and operator documentation

C. design a provider adapter that is disabled by default

The recommended default is not to enable a real provider immediately. A future
adapter should be planned as an opt-in, disabled-by-default extension with no
API key requirement until explicitly configured outside the MVP foundation.
