# Generated Views

Files under `views/` are generated conceptual views from object stores. A
BOM-like table may be generated here, but it is never source of truth.

Required metadata for generated views should state:

- generated from stores
- generation time or ordering
- included objects
- limitations
- source_of_truth: false

Editing a generated view must not change truth state directly.
