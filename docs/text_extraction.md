# Text Extraction Artifacts

Extracted artifacts are processing artifacts, not Evidence.

Text extraction requires a Source with status `qualified` or `limited`.
Candidate, excluded, review-required, and superseded Sources cannot produce
extracted artifacts.

This step writes metadata and text files under `extracted/`. It does not create
Evidence, Claims, BOM Items, Human Review decisions, or generated BOM views.

Plain text-like files such as `.txt`, `.md`, and `.csv` are copied into
extracted text artifacts. PDF and unsupported binary parsing is not implemented
in this MVP step; those attempts create unreadable extraction metadata with an
explicit limitation.

Extraction success, blocked attempts, and failed extraction attempts create
Audit Events.
