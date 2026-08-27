# Source Registry

Source is a raw information container, not Evidence.

Manual Source upload and registration is the first MVP input path. A Source
object records the raw file reference, source type, origin, context, target
device context, applicability, quality note, and qualification status.

Registering a Source copies the raw file under `sources/` and creates a Source
object under `stores/source/`. This step does not parse the file, extract text,
inspect PDF content, create Evidence, create Claims, or integrate BOM Items.

Source qualification determines whether the Source can later produce Evidence.
Only `qualified` and `limited` Sources can produce Evidence in later phases.
Excluded, candidate, review-required, and superseded Sources cannot produce
Evidence.

Source state changes create append-only Audit Events in `stores/audit/`.
