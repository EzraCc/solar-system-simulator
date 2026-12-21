# v1 data snapshot (frozen 2026-12-20)

v1 (`index.html`, `src/`) is a deprecated prototype. On 2026-12-20 the user
asked to freeze it, so audited flights with physics coast legs (engine 0.18.0)
don't reach an app that would draw them wrongly. v1 reads its flights and body
fixes from this folder, copied from `data/` at commit f6cd8b6 (main, PR #75).

- Copied: `data/flights/` (all), `data/bodies/info.json`,
  `planet_fixes.json`, `small_body_fixes.json`.
- Still read live from `data/`: images (`data/images/textures/manifest.json`,
  `credits.json`) and the textures they list; `sources.html` reads
  `data/catalog/missions.json`.
- `data/` stays the canonical source for v2 and the tools. Don't update this
  snapshot.
