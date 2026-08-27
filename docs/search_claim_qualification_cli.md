# Operator-guided Claim Qualification CLI

## Purpose

`scripts.search_claim_qualification_cli` qualifies reviewed, converted web
Claims only after an explicit decision and a separate explicit application.
Conversion does not qualify a Claim automatically.

Qualification eligibility is delegated to the existing web Claim
qualification gate. Each Claim must reference converted formal Evidence, and
that Evidence must preserve its Review Decision, candidate origin, Source
Location, and registered web Source. The Source must have captured cache
provenance and be qualified for Evidence Candidate extraction.

## Stage Boundaries

The planning and decision-building functions are read-only. Recording the
decision requires `--confirm-qualification`. Applying it requires the separate
`--confirm-application` flag.

Qualified item and material Claims become eligible for later BOM planning but
are not integrated automatically. A source-explicit process-related Claim may
be qualified only as a normal Claim about source wording. It remains
boundary-restricted, BOM-integration-ineligible, and unintegrated.

## Commands

```bash
python -m scripts.search_claim_qualification_cli status --root . --claim-id claim_web_search_housing_exists --claim-id claim_web_search_housing_material_abs
python -m scripts.search_claim_qualification_cli plan-qualification --root . --decision-id web_claim_qualification_decision_search_demo_001 --claim-id claim_web_search_housing_exists --claim-id claim_web_search_housing_material_abs --reviewer operator --rationale "Reviewed converted Claims have complete Evidence and Source provenance."
python -m scripts.search_claim_qualification_cli create-decision --root . --decision-file /path/to/completed_claim_qualification_decision.json --confirm-qualification
python -m scripts.search_claim_qualification_cli apply-qualification --root . --decision-id web_claim_qualification_decision_search_demo_001 --confirm-application
python -m scripts.search_claim_qualification_cli verify-qualification --root . --application-id web_claim_qualification_application_web_claim_qualification_decision_search_demo_001
```

Qualification creates no BOM Item, material field update, Conflict, Unknown,
or Gap. Inspect the qualification report before planning integration.

