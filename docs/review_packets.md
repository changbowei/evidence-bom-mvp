# Review Packets

Human Review is structured. Review candidates target Evidence BOM objects, not
BOM table rows.

Every review candidate or decision template must include the review target,
object type, decision, reason, Evidence considered, state effect, and audit
requirement. Free-text-only review is rejected because it cannot safely update
knowledge state or audit history.

Step 13A creates Human Review Decision candidates and Markdown review packets
under `stores/review/`. Packets remind reviewers to act on the underlying
objects and not directly edit a BOM table.

Step 13A does not apply decisions to Claims, BOM Items, Evidence, Unknown
Values, Gap Reports, Conflicts, material fields, lifecycle objects, or generated
views. Step 13B will apply valid structured review decisions to target objects.
