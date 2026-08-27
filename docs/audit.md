# Audit Event Foundation

Audit Trail is append-only conceptual history, not a debug log.

Every future semantic state change must create an Audit Event. Each event must
preserve the audited object, event name, prior state, resulting state, trigger,
reason, and ordering information.

Audit files live under:

```text
stores/audit/<audit_id>.json
```

Existing audit events must not be overwritten. If an object changes again, the
change must create a new Audit Event instead of modifying the prior event.

Audit replay is not implemented yet. This step only creates the append-only
foundation and deterministic event ordering support that replay will use later.
