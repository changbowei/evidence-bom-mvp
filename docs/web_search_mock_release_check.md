# Mock Search Candidate Release Check

Codex Step 47 adds a release-style check for the mocked search result adapter baseline.

The check verifies that the local mock search fixture, search result adapter report, search demo closure report, and deterministic Web Source Candidate packet are all present and candidate-only.

This is not live search. The checker does not call search engines, fetch URLs, require search API keys, use browser automation, call AI providers, or create a one-shot prompt-to-BOM path.

Search results are not Evidence. Search snippets are not Evidence. URLs are not Evidence. The only permitted object output from the mocked search path is:

- `stores/lifecycle/web_source_candidate_packet_mock_search_001.json`

The release check confirms that no matching mock-search objects were created in:

- `stores/source/`
- `stores/evidence/`
- `stores/claim/`
- `stores/bom/`
- `stores/conflict/`
- `stores/unknown_gap/`
- `stores/review/`

It also confirms that live search and network access remain disabled, the mock fetch adapter still reports live fetch disabled, and the web-assisted v0.2 baseline remains stable.

Run:

```bash
python -m scripts.web_search_mock_release_check --root .
```

Outputs:

- `views/web_search_mock_release_report.json`
- `views/web_search_mock_release_report.md`

`ready_to_tag_web_search_mock_v0.2.1` means the local mock-search candidate-intake extension is release-ready. It does not mean real search exists, URLs are fetched, snippets are Evidence, or downstream Source / Evidence / Claim / BOM objects are created.

Next work may manually tag `web-search-mock-v0.2.1` or plan a disabled-by-default live search adapter. Any future live search must remain explicit, operator-controlled, disabled by default, provenance-aware, and unable to directly create Evidence, Claims, or BOM Items.
