# Web Manual E2E Closure

Codex Step 40 verifies the controlled manual web-assisted Evidence BOM path
end to end.

This is not real web search. It does not fetch live webpages, call external
APIs, call AI providers, or turn an AI answer into a BOM. It inspects the local
controlled fixture state that was already created by earlier reviewed and
audited steps.

## Covered Path

The closure check verifies this chain:

```text
Web Source Candidate
-> registered Web Source
-> cached provenance artifact
-> Source qualification
-> Evidence Candidate
-> Claim Candidate
-> Review Packet
-> Review Decision / Application
-> converted Evidence / Claim
-> qualified Claim
-> BOM integration decision / application
-> web-derived BOM Item
-> generated Evidence BOM view
```

The report confirms that the final BOM Item is supported by Claims, not
Evidence directly. The material value `ABS` is visible only because the
qualified material Claim and converted Evidence support it.

## Boundaries

Generated Evidence BOM views remain summaries and are not source of truth.
Corrections must target underlying objects and audited workflows.

Source-explicit process wording remains a normal qualified Claim. It is
excluded from BOM process fields and does not create process selection,
process recommendation, manufacturing feasibility, process entities, or
manufacturing route data.

The closure report remains `ready_with_limitations` in scope language because
the fixture is controlled and partial, not a complete gold BOM.

## Command

```bash
python -m scripts.web_manual_e2e_closure --root .
```

The command writes:

- `views/web_manual_e2e_closure_report.json`
- `views/web_manual_e2e_closure_report.md`

It may append one Audit Event for the closure report. It does not create or
repair Source, Evidence, Claim, BOM, Conflict, Unknown / Gap, Review, or
Lifecycle objects.
