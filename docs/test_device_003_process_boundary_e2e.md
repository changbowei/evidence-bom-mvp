# test_device_003_process_boundary End-to-End Fixture

`test_device_003_process_boundary` exercises source-explicit process wording.
It is not a complete gold BOM.

The runner uses existing modules to create:

```text
Source -> Extracted Artifact -> Evidence -> Claim -> BOM Item -> Material Field Group -> Views -> Expected Checks -> Audit Replay -> Readiness
```

The fixture Source states that the test device includes a housing and that the
housing is injection molded ABS. The process wording may be preserved only as a
normal Claim with `claim_type: source-explicit process-related`.

The BOM must not contain selected process, recommended process, manufacturing
feasibility, process selection, process recommendation, or process entity
fields. The process-related Claim is not integrated into the BOM Item as a
process field.

Material may be known as ABS only through the material Claim and supporting
Evidence. Material does not imply a manufacturing process, and material grade
or composition are not inferred.

The expected final readiness is `ready_with_limitations`, not fake ready,
because the fixture is partial and no complete gold BOM is present.
