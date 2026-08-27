# Live Search Runtime Safety

Future provider transport defaults to a 10-second timeout with a hard maximum
of 30 seconds, at most 10 results by default and 50 by policy, and no more than
10 requests per minute by default. Retry limit is one for transient failures,
with bounded exponential backoff and provider retry hints respected.

Provider 429 responses must stop or back off without a retry storm. Provider
5xx failures may receive at most one bounded retry. Authentication errors are
never retried automatically. Malformed responses are rejected. Partial
responses produce no candidate payload unless a future explicitly modeled
incomplete state is approved.

Failure atomicity is mandatory: timeout, outage, authentication failure,
rate-limit failure, malformed data, and normalization failure create no Source,
Evidence, Claim, BOM Item, Review, Conflict, Unknown/Gap, or partial candidate
packet. A Search Result Candidate payload is assembled only after the complete
response validates. Release checks never use live internet.

The atomic outcome is explicit: no Source, no Evidence, no Claim, and no BOM
object is created; downstream knowledge-store mutation count remains zero.
