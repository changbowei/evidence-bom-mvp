# Live Search Readiness Check

The readiness gate validates the **CONDITIONAL_GO** risk review, disabled
runtime configuration, blocked provider adapter, provider contract, fake
provider demo, URL policy, credential redaction, failure atomicity, untrusted
content boundary, candidate-only output, and accepted release baselines.

Run:

```bash
python -m scripts.live_search_readiness_check --root .
```

Passing output recommends `ready_for_opt_in_real_provider_integration`. This
means Step 60 may implement one explicitly opt-in provider behind the approved
contract. It does not enable search, network access, provider clients, URL
fetching, or downstream knowledge creation in this step.
