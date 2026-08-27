# test_device_005_bad_source_exclusion End-to-End Boundary Fixture

`test_device_005_bad_source_exclusion` exercises wrong-target Source exclusion.
It is not a complete gold BOM.

The fixture Source describes a different device and an accessory charger that is
not part of the target test device. The runner registers that Source, qualifies
it as excluded, and verifies that it cannot produce Evidence.

The excluded Source does not create extracted artifacts, Evidence, Claims, or
BOM Items for fixture 005. Source exclusion is audited through Source
registration, Source qualification, blocked extraction, and the fixture run
Audit Event.

The expected final readiness is `ready_with_limitations`, not fake ready,
because the fixture is partial, has no complete gold BOM, and intentionally
produces no BOM Items from the excluded Source.
