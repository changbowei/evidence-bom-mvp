# Claim Creation

Claim objects are created from Evidence objects or from an explicit inference
justification. A Claim is not Evidence: Evidence is located source content,
while a Claim is an atomic assertion derived from that support.

A Claim is not a BOM Item. Claim creation does not write BOM objects, generate
BOM output, or update generated views. BOM integration happens in the next
step.

Every Claim must include a claim statement, claim type, target object, target
field or relation, claim value, applicability, status, atomicity status, target
alignment, and either supporting Evidence or inference justification.

Claims must be atomic. Non-atomic Claims may remain candidates for later
decomposition, but they cannot be promoted to qualified or accepted. Off-target
Claims also cannot be promoted to qualified or accepted.

Supported Claim statuses are:

- candidate
- qualified
- rejected
- unresolved
- decomposed
- superseded
- accepted
- review_required

Source-explicit process-related Claims are allowed only as normal Claims
supported by Evidence. They must not become manufacturing process selections or
BOM fields.

Claim creation and Claim status changes create append-only Audit Events.
