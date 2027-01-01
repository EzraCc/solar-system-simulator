# What we leave out, and what it would change (engine 0.42.3)

Written 2026-12-31 by `tools/physics_gaps.py --record`. Don't edit by hand. Our reading of it: [README](README.md).

Each row is one real stretch flown twice, with the force and without it, and compared at the end. "Worth adding" is a tenth or more of what
a real path may miss by (60 s along it, 1,000 km off it), "small" a hundredth or more.

| Force | Stretch | Along the path | Off the path | Worth it? | Flown by |
|---|---|---|---|---|---|
| The air at the lowest point (Jacchia-Roberts, medium Sun) | Lucy 360 km above Earth, and 180 days after | 25 s | 794 km | **worth adding** | GMAT, with and without |
| The solar wind's pressure (2e-9 N/m2 at 1 AU) | BepiColombo 235 km above Mercury, and 60 days after | 2.6 s | 34 km | small | our engine, with and without |
| A planet's shadow switching sunlight off | Lucy 360 km above Earth, and 180 days after | 0.68 s | 19 km | small | our engine, with and without |
| The planet's finer gravity (degree 9 to 20), past the degree 8 we use | BepiColombo 550 km above Venus (2021-08-10), and 45 days after | 0.29 s | 17 km | small | GMAT, with and without |
| The solar wind's pressure (2e-9 N/m2 at 1 AU) | Lucy 360 km above Earth, and 180 days after | 0.45 s | 13 km | small | our engine, with and without |
| The planet's finer gravity (degree 9 to 20), past the degree 8 we use | Lucy 360 km above Earth, and 180 days after | 0.65 s | 6.8 km | small | GMAT, with and without |
| The solar wind's pressure (2e-9 N/m2 at 1 AU) | Psyche in the asteroid belt, a year | 0.22 s | 4.3 km | no | our engine, with and without |
| The solar wind's pressure (2e-9 N/m2 at 1 AU) | Lucy between planets, a year | 0.097 s | 3.9 km | no | our engine, with and without |
| The pull of Ceres and Vesta, on craft that don't name them | Psyche in the asteroid belt, a year | 0.02 s | 2.4 km | no | our engine, with and without |
| A planet's shadow switching sunlight off | BepiColombo 235 km above Mercury, and 60 days after | 0.097 s | 0.093 km | no | our engine, with and without |
| Light and heat from the planet passed | Lucy 360 km above Earth, and 180 days after | 0.034 s | 1.3 km | no | our engine, with and without |
| The solar wind's pressure (2e-9 N/m2 at 1 AU) | Parker Solar Probe, two passes of the Sun, 180 days | 0.065 s | 0.0013 km | no | our engine, with and without |
| Earth's tides | Lucy 360 km above Earth, and 180 days after | 0.06 s | 0.57 km | no | GMAT, with and without |
| Light and heat from the planet passed | BepiColombo 235 km above Mercury, and 60 days after | 0.06 s | 0.74 km | no | our engine, with and without |
| The Sun's flattening (J2 2.2e-7, DE440) | Parker Solar Probe, two passes of the Sun, 180 days | 0.016 s | 0.83 km | no | our engine, with and without |
| The Sun's flattening (J2 2.2e-7, DE440) | BepiColombo 235 km above Mercury, and 60 days after | 0.025 s | 0.32 km | no | our engine, with and without |
| Relativity near the planets (each planet's own term) | Lucy 360 km above Earth, and 180 days after | 0.016 s | 0.12 km | no | our engine, with and without |
| The pull of Ceres and Vesta, on craft that don't name them | Lucy between planets, a year | 0.013 s | 0.15 km | no | our engine, with and without |
| The planet's finer gravity (degree 9 to 20), past the degree 8 we use | Psyche 4,600 km above Mars (2026-05-15), and 180 days after | 0.0047 s | 0.15 km | no | GMAT, with and without |
| The pull of Ceres and Vesta, on craft that don't name them | Lucy 360 km above Earth, and 180 days after | 0.0084 s | 0.13 km | no | our engine, with and without |
| The Sun's spin dragging space (Lense-Thirring, 1.90e41 kg m2/s) | Parker Solar Probe, two passes of the Sun, 180 days | 0.00054 s | 0.029 km | no | our engine, with and without |
| The Sun's flattening (J2 2.2e-7, DE440) | Lucy 360 km above Earth, and 180 days after | 5.3e-05 s | 0.018 km | no | our engine, with and without |
| The Sun's spin dragging space (Lense-Thirring, 1.90e41 kg m2/s) | BepiColombo 235 km above Mercury, and 60 days after | 0.00095 s | 0.012 km | no | our engine, with and without |
| Relativity near the planets (each planet's own term) | BepiColombo 235 km above Mercury, and 60 days after | 0.00076 s | 0.0098 km | no | our engine, with and without |
| Earth's tides | OSIRIS-REx 17,200 km above Earth, and 180 days after | 0.0004 s | 0.013 km | no | GMAT, with and without |
| The pull of Ceres and Vesta, on craft that don't name them | BepiColombo 235 km above Mercury, and 60 days after | 0.00065 s | 0.0083 km | no | our engine, with and without |
| The Sun's spin dragging space (Lense-Thirring, 1.90e41 kg m2/s) | Lucy 360 km above Earth, and 180 days after | 0.00019 s | 0.0069 km | no | our engine, with and without |
| Relativity near the planets (each planet's own term) | Parker Solar Probe, two passes of the Sun, 180 days | 0.00023 s | 0.0006 km | no | our engine, with and without |
| The pull of Ceres and Vesta, on craft that don't name them | Parker Solar Probe, two passes of the Sun, 180 days | 9.5e-05 s | 0.0039 km | no | our engine, with and without |
| The planet's finer gravity (degree 9 to 20), past the degree 8 we use | OSIRIS-REx 17,200 km above Earth, and 180 days after | 9.6e-05 s | 0.00089 km | no | GMAT, with and without |
| Relativity near the planets (each planet's own term) | Psyche in the asteroid belt, a year | 2.1e-05 s | 0.00012 km | no | our engine, with and without |
| The Sun's flattening (J2 2.2e-7, DE440) | Psyche in the asteroid belt, a year | 1.3e-05 s | 0.00024 km | no | our engine, with and without |
| Relativity near the planets (each planet's own term) | Lucy between planets, a year | 1.4e-06 s | 6.8e-05 km | no | our engine, with and without |
| The Sun's flattening (J2 2.2e-7, DE440) | Lucy between planets, a year | 7e-07 s | 3.6e-05 km | no | our engine, with and without |
| The Sun's spin dragging space (Lense-Thirring, 1.90e41 kg m2/s) | Psyche in the asteroid belt, a year | 1.4e-06 s | 1.9e-05 km | no | our engine, with and without |
| The Sun's spin dragging space (Lense-Thirring, 1.90e41 kg m2/s) | Lucy between planets, a year | 1.8e-07 s | 2.8e-06 km | no | our engine, with and without |
