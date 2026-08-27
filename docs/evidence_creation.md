# Evidence Creation

Evidence is created from extracted artifacts after a Source has been registered,
qualified, and processed into an extraction artifact.

Evidence is not Source. A Source is the raw information container and file
reference. Evidence is a selected, located piece of extracted content that can
support future Claims.

Evidence is not Claim. Evidence does not assert BOM truth by itself, does not
qualify a Claim, and does not create Claim objects in this step.

Evidence does not directly support BOM Item. The required path remains:

```text
Source -> Evidence -> Claim -> BOM Item
```

Every Evidence object must include Source Location, modality, content,
directness, quality, extracted artifact link, Source id, and Source reference.
Citation-only content such as a bare page reference is rejected because a
citation is not Evidence content.

Extracted artifacts become Evidence only after explicit Evidence object
creation. Evidence objects are stored under `stores/evidence/`; extracted
artifacts remain processing outputs under `extracted/`.

Successful Evidence creation creates an Audit Event. Claim creation happens in
the next step.
