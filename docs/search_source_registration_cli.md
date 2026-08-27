# Operator-guided Source Registration CLI

Codex Step 51 adds an explicit operator boundary between a Web Source
Candidate packet and Source registration. A candidate is not a Source, search
rank is not authority, and neither a result URL nor a discovery snippet is
Evidence.

## Inspect Candidates

Status and candidate listing are read-only:

```bash
python -m scripts.search_source_registration_cli status --root . \
  --packet-id web_source_candidate_packet_mock_search_001

python -m scripts.search_source_registration_cli list-candidates --root . \
  --packet-id web_source_candidate_packet_mock_search_001
```

The listing exposes packet order and any recorded rank for operator context,
but marks rank as non-authoritative. The CLI never chooses the first result,
rank 1, or an authority hint automatically.

## Plan Registration

An operator must provide the exact candidate and proposed Source IDs:

```bash
python -m scripts.search_source_registration_cli plan-registration --root . \
  --packet-id web_source_candidate_packet_mock_search_001 \
  --candidate-id web_source_candidate_packet_mock_search_001_candidate_001 \
  --source-id source_web_search_registration_demo_001
```

The plan is not a Source object. It performs no registration, fetch, cache,
qualification, extraction, Evidence creation, Claim creation, or BOM
integration. Planning does not append a registration Audit Event.

## Explicit Registration

Registration is blocked unless `--confirm-registration` is present:

```bash
python -m scripts.search_source_registration_cli register-source --root . \
  --packet-id web_source_candidate_packet_mock_search_001 \
  --candidate-id web_source_candidate_packet_mock_search_001_candidate_001 \
  --source-id source_web_search_registration_demo_001 \
  --confirm-registration
```

The command delegates to the existing Web Source registry adapter. It creates
one Source metadata object and its local metadata stub. The Source remains
`not_cached`, qualification `pending`, `not_extracted`, and not Evidence
eligible. Existing registry audit behavior records the semantic registration.

## Verify Boundaries

```bash
python -m scripts.search_source_registration_cli verify-source --root . \
  --source-id source_web_search_registration_demo_001
```

Verification checks that no cache or extracted artifact and no Evidence,
Claim, BOM Item, Conflict, Unknown Value, Gap Report, or Review object was
created for the Source. Live search and live fetch remain disabled.

Any later local mock fetch/cache capture and Source qualification are separate
manual commands. Registration does not execute them automatically, and a
registered Source is still not Evidence.

`views/search_source_registration_report.json` and `.md` are generated reports,
not source of truth.
