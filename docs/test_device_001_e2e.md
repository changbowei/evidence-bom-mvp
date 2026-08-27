# test_device_001 End-to-End Fixture

`test_device_001` is a controlled fixture for exercising the local-first
Evidence BOM MVP pipeline. It is not a complete gold BOM.

The runner uses deterministic fixture text and existing modules to exercise:

```text
Source -> Evidence -> Claim -> BOM Item -> Material Unknown -> Unknown / Gap -> Views -> Expected Checks -> Audit Replay -> Readiness
```

The fixture Source states that the test device includes a battery pack. It also
states that the battery pack material is not specified. Material therefore
remains explicit Unknown, and a Gap Report records the missingness and impact.

The expected final readiness is `ready_with_limitations`, not fake ready,
because the fixture is partial and material remains unresolved.

No manufacturing process selection is performed.
