# test_device_002_material_known End-to-End Fixture

`test_device_002_material_known` exercises a controlled fixture where material
is explicitly stated by a Source. It is not a complete gold BOM.

The runner uses existing modules to create:

```text
Source -> Extracted Artifact -> Evidence -> Claim -> BOM Item -> Material Field Group -> Views -> Expected Checks -> Audit Replay -> Readiness
```

The fixture Source states that the test device includes a housing and that the
housing material is ABS. Material is set only from the qualified material Claim
and its supporting Evidence.

Material grade and composition are not inferred from ABS. No manufacturing
process is selected or recommended.

The expected final readiness is `ready_with_limitations`, not fake ready,
because the fixture is partial and no complete gold BOM is present.
