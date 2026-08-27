# Operator Workflow Release Check

Codex Step 58A is the release gate for `operator-web-research-v0.3`. It
certifies the deterministic operator-guided workflow from local mock search
result intake through controlled, Claim-supported BOM integration.

## Certified Workflow

The gate verifies the existing separated stages: Web Source Candidate intake,
explicit Source registration, local cache and provenance capture, Source
qualification, Evidence Candidate extraction, Claim Candidate generation,
pending Review Packet creation, structured Review Decision, reviewed
Evidence/Claim conversion, Claim qualification, BOM integration, and generated
Evidence BOM view.

Every mutating stage remains separately confirmed. The gate rejects missing
blocked-attempt evidence, stage chaining, direct Evidence or candidate support
for BOM, incomplete traceability, persistent operator-demo objects, unsupported
material specificity, or process integration.

## Release Boundary

This is a deterministic mock-search release. Live search and live URL fetch
remain disabled. Network access and provider clients remain disabled, and no
API key is required. The gate does not certify external research, automatic
background research, real AI providers, or one-shot search-to-BOM behavior.

The controlled material result is `ABS`, supported by a qualified material
Claim and formal Evidence. Grade and composition remain explicitly unknown.
Source-explicit process wording may remain a normal Claim, but it stays outside
BOM integration. Generated views remain projections and are never sources of
truth.

## Run

```bash
python -m scripts.operator_workflow_release_check --root .
```

Outputs:

- `views/operator_workflow_release_report.json`
- `views/operator_workflow_release_report.md`

`ready_to_tag_operator_web_research_v0.3` means all Step 57, prior release,
runtime profile, policy, validation, Audit Replay, traceability, material, and
process boundaries passed. Any release blocker produces
`not_ready_to_tag_operator_web_research_v0.3` with structured issues.
