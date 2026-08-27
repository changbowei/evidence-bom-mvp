# MVP Limitations

The current Evidence BOM MVP is a local deterministic foundation, not a
production BOM system.

Known limitations:

- Fixtures are partial regression packets.
- Current fixture readiness is expected to be `ready_with_limitations`.
- No complete gold BOM exists for the current fixtures.
- Generated views are not source of truth.
- AI candidate generation is mock-only and candidate-only.
- No manufacturing process selection is implemented.
- No production API, UI, or database is implemented.
- Human Review remains structured and required for decisions beyond
  deterministic fixture runs.
- Audit Replay and readiness reports inspect current state; they do not repair
  knowledge objects.

Future work can improve CLI ergonomics, add more fixtures, or plan real AI
provider integration while preserving Source -> Evidence -> Claim -> BOM Item
separation.
