# Mission audit status

One row per mission worked on since the JPL Horizons data checks began (2026-12-22). Blank = not done.
Update the row in the same pull request that finishes a step.

| Mission | Status | Horizons pulled | Horizons cleaned | Waypoints created | Mission details updated | Files |
|---|---|---|---|---|---|---|
| STEREO-A | audited | 2026-12-22 | 2026-12-22 | 2026-12-23 | 2026-12-23 | [audit](stereo_a.md), [flight data](../../data/flights/stereo_a.json), [data check](../../data/horizons-check/stereo_a/) |
| STEREO-B | audited | 2026-12-22 | 2026-12-22 | 2026-12-23 | 2026-12-23 | [audit](stereo_b.md), [flight data](../../data/flights/stereo_b.json), [data check](../../data/horizons-check/stereo_b/) |
| Lucy | audited | 2026-12-22 | 2026-12-22 | 2026-12-31 | 2026-12-23 | [audit](lucy.md), [flight data](../../data/flights/lucy.json), [data check](../../data/horizons-check/lucy/) |
| BepiColombo | audited | 2026-12-22 | 2026-12-22 | 2026-12-23 | 2026-12-23 | [audit](bepicolombo.md), [flight data](../../data/flights/bepicolombo.json), [data check](../../data/horizons-check/bepicolombo/) |
| Parker Solar Probe | audited | 2026-12-22 | 2026-12-22 | 2026-12-23 | 2026-12-23 | [audit](psp.md), [flight data](../../data/flights/psp.json), [data check](../../data/horizons-check/psp/) |
| Psyche | audited | 2026-12-23 | 2026-12-23 | 2026-12-23 | 2026-12-23 | [audit](psyche.md), [flight data](../../data/flights/psyche.json), [data check](../../data/horizons-check/psyche/) |
| Dawn | audited | 2026-12-23 | 2026-12-23 | 2026-12-23 | 2026-12-23 | [audit](dawn.md), [flight data](../../data/flights/dawn.json), [data check](../../data/horizons-check/dawn/) |
| New Horizons | audited | 2026-12-23 | 2026-12-23 | 2026-12-31 | 2026-12-22 | [audit](new_horizons.md), [flight data](../../data/flights/new_horizons.json), [data check](../../data/horizons-check/new_horizons/) |
| OSIRIS-REx | audited | 2026-12-23 | 2026-12-23 | 2026-12-24 | 2026-12-24 | [audit](osiris_rex.md), [flight data](../../data/flights/osiris_rex.json), [data check](../../data/horizons-check/osiris_rex/) |
| Hayabusa2 | audited | 2026-12-24 | 2026-12-24 | 2026-12-24 | 2026-12-24 | [audit](hayabusa2.md), [flight data](../../data/flights/hayabusa2.json), [data check](../../data/horizons-check/hayabusa2/) |
| Deep Space 1 | audited | 2026-12-25 | 2026-12-25 | 2026-12-25 | 2026-12-25 | [audit](deep_space_1.md), [flight data](../../data/flights/deep_space_1.json), [data check](../../data/horizons-check/deep_space_1/) |
| Hayabusa | audited | 2026-12-25 | 2026-12-25 | 2026-12-27 | 2026-12-27 | [audit](hayabusa.md), [flight data](../../data/flights/hayabusa.json), [data check](../../data/horizons-check/hayabusa/) |

**Next:** a check of the audited missions' launches, Hayabusa2 first.

- **Pulled:** the trajectory files behind the Horizons record were fetched.
- **Cleaned:** the data check is done ([what it found](../../data/horizons-check/README.md)).
- **Waypoints:** placed from the checked data. Earlier placements don't count.
- **Mission details:** the text, sources, and chapters in the flight file.

**Accuracy limit for a craft's path:** 60 seconds along the path and 1,000 km off it
([how it was chosen](../fit-reports/audit-bounds.md), section 4). What each audit covers:
[flight audit checklist](../flight-audit-checklist.md).
