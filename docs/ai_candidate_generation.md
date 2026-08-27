# AI Candidate Generation

Step 20 prepares safe AI-assisted candidate generation interfaces without
calling external AI services.

AI may propose candidates only. Candidate packets are stored as Candidate
Lifecycle objects under `stores/lifecycle/` and remain separate from Evidence,
Claim, and BOM Item stores.

The mock provider is deterministic and local. It can read extracted text
artifacts or existing Evidence objects, then propose:

- Evidence candidate content.
- Claim candidate statements.
- Material Claim candidates in future extensions.
- Conflict candidates in future extensions.
- Confidence suggestions as candidate metadata.

Candidate packets do not directly create confirmed Evidence, confirmed Claims,
BOM Items, generated BOM output, or final BOM truth. Deterministic validation
and structured Human Review remain required before any candidate can affect
knowledge state through existing creation modules.

No manufacturing process selection, recommendation, route, ranking, or
feasibility assessment is allowed inside BOM or candidate packet output.
Source-explicit process-related text may be preserved only as a proposed Claim
candidate when it is explicitly present in source-backed Evidence content.

Real AI API integration is deferred. This step implements the mock provider
only.
