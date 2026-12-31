# What we leave out, and what it would change (engine 0.40.0)

Written 2026-12-31 by `tools/physics_gaps.py --record`. Don't edit by hand. Our reading of it: [README](README.md).

Each row is one real stretch flown twice, with the force and without it, and compared at the end. "Worth adding" is a tenth or more of what
a real path may miss by (60 s along it, 1,000 km off it), "small" a hundredth or more.

| Force | Stretch | Along the path | Off the path | Worth it? | Flown by |
|---|---|---|---|---|---|
| The air at the lowest point (Jacchia-Roberts, medium Sun) | Lucy 360 km above Earth, and 180 days after | 25 s | 794 km | **worth adding** | GMAT, with and without |
| Sunlight's drag on a moving craft (Poynting-Robertson) | Parker Solar Probe, two passes of the Sun, 180 days | 14 s | 26 km | **worth adding** | our engine, with and without |
| DE440's masses in place of ours (Sun, planets, Moon) | BepiColombo 235 km above Mercury, and 60 days after | 6.2 s | 75 km | **worth adding** | our engine, with and without |
| The solar wind's pressure (2e-9 N/m2 at 1 AU) | BepiColombo 235 km above Mercury, and 60 days after | 2.6 s | 34 km | small | our engine, with and without |
| A planet's shadow switching sunlight off | Lucy 360 km above Earth, and 180 days after | 0.67 s | 19 km | small | our engine, with and without |
| The planet's finer gravity (degree 9 to 20), past the degree 8 we use | BepiColombo 550 km above Venus (2021-08-10), and 45 days after | 0.29 s | 17 km | small | GMAT, with and without |
| The solar wind's pressure (2e-9 N/m2 at 1 AU) | Lucy 360 km above Earth, and 180 days after | 0.42 s | 13 km | small | our engine, with and without |
| The planet's finer gravity (degree 9 to 20), past the degree 8 we use | Lucy 360 km above Earth, and 180 days after | 0.65 s | 6.8 km | small | GMAT, with and without |
| Sunlight's drag on a moving craft (Poynting-Robertson) | Lucy 360 km above Earth, and 180 days after | 0.36 s | 1.2 km | no | our engine, with and without |
| The solar wind's pressure (2e-9 N/m2 at 1 AU) | Psyche in the asteroid belt, a year | 0.22 s | 4.3 km | no | our engine, with and without |
| The solar wind's pressure (2e-9 N/m2 at 1 AU) | Lucy between planets, a year | 0.097 s | 3.9 km | no | our engine, with and without |
| The pull of Ceres and Vesta, on craft that don't name them | Psyche in the asteroid belt, a year | 0.02 s | 2.4 km | no | our engine, with and without |
| Sunlight's drag on a moving craft (Poynting-Robertson) | BepiColombo 235 km above Mercury, and 60 days after | 0.017 s | 1.9 km | no | our engine, with and without |
| A planet's shadow switching sunlight off | BepiColombo 235 km above Mercury, and 60 days after | 0.097 s | 0.093 km | no | our engine, with and without |
| Light and heat from the planet passed | Lucy 360 km above Earth, and 180 days after | 0.015 s | 1.1 km | no | our engine, with and without |
| The solar wind's pressure (2e-9 N/m2 at 1 AU) | Parker Solar Probe, two passes of the Sun, 180 days | 0.065 s | 0.0013 km | no | our engine, with and without |
| Light and heat from the planet passed | BepiColombo 235 km above Mercury, and 60 days after | 0.058 s | 0.71 km | no | our engine, with and without |
| Earth's tides | Lucy 360 km above Earth, and 180 days after | 0.057 s | 0.5 km | no | GMAT, with and without |
| The Sun's flattening (J2 2.2e-7, DE440) | Parker Solar Probe, two passes of the Sun, 180 days | 0.016 s | 0.83 km | no | our engine, with and without |
| Sunlight's drag on a moving craft (Poynting-Robertson) | Lucy between planets, a year | 0.037 s | 0.31 km | no | our engine, with and without |
| Sunlight's drag on a moving craft (Poynting-Robertson) | Psyche in the asteroid belt, a year | 0.011 s | 0.54 km | no | our engine, with and without |
| DE440's masses in place of ours (Sun, planets, Moon) | Lucy 360 km above Earth, and 180 days after | 0.028 s | 0.15 km | no | our engine, with and without |
| The Sun's flattening (J2 2.2e-7, DE440) | BepiColombo 235 km above Mercury, and 60 days after | 0.027 s | 0.35 km | no | our engine, with and without |
| Relativity near the planets (each planet's own term) | Lucy 360 km above Earth, and 180 days after | 0.024 s | 0.26 km | no | our engine, with and without |
| The pull of Ceres and Vesta, on craft that don't name them | Lucy between planets, a year | 0.013 s | 0.15 km | no | our engine, with and without |
| The pull of Ceres and Vesta, on craft that don't name them | Lucy 360 km above Earth, and 180 days after | 0.011 s | 0.16 km | no | our engine, with and without |
| The Sun's flattening (J2 2.2e-7, DE440) | Lucy 360 km above Earth, and 180 days after | 0.0079 s | 0.17 km | no | our engine, with and without |
| The planet's finer gravity (degree 9 to 20), past the degree 8 we use | Psyche 4,600 km above Mars (2026-05-15), and 180 days after | 0.0047 s | 0.15 km | no | GMAT, with and without |
| The Sun's spin dragging space (Lense-Thirring, 1.90e41 kg m2/s) | Lucy 360 km above Earth, and 180 days after | 0.0033 s | 0.084 km | no | our engine, with and without |
| DE440's masses in place of ours (Sun, planets, Moon) | Psyche in the asteroid belt, a year | 0.0024 s | 0.047 km | no | our engine, with and without |
| DE440's masses in place of ours (Sun, planets, Moon) | Parker Solar Probe, two passes of the Sun, 180 days | 0.0025 s | 0.0004 km | no | our engine, with and without |
| The Sun's spin dragging space (Lense-Thirring, 1.90e41 kg m2/s) | Parker Solar Probe, two passes of the Sun, 180 days | 0.00054 s | 0.029 km | no | our engine, with and without |
| The Sun's spin dragging space (Lense-Thirring, 1.90e41 kg m2/s) | BepiColombo 235 km above Mercury, and 60 days after | 0.0011 s | 0.016 km | no | our engine, with and without |
| DE440's masses in place of ours (Sun, planets, Moon) | Lucy between planets, a year | 0.00086 s | 0.018 km | no | our engine, with and without |
| Earth's tides | OSIRIS-REx 17,200 km above Earth, and 180 days after | 0.00041 s | 0.013 km | no | GMAT, with and without |
| The pull of Ceres and Vesta, on craft that don't name them | BepiColombo 235 km above Mercury, and 60 days after | 0.00075 s | 0.011 km | no | our engine, with and without |
| Relativity near the planets (each planet's own term) | BepiColombo 235 km above Mercury, and 60 days after | 0.00071 s | 0.0097 km | no | our engine, with and without |
| The pull of Ceres and Vesta, on craft that don't name them | Parker Solar Probe, two passes of the Sun, 180 days | 9.7e-05 s | 0.0039 km | no | our engine, with and without |
| Relativity near the planets (each planet's own term) | Parker Solar Probe, two passes of the Sun, 180 days | 0.00023 s | 0.0006 km | no | our engine, with and without |
| The planet's finer gravity (degree 9 to 20), past the degree 8 we use | OSIRIS-REx 17,200 km above Earth, and 180 days after | 3e-05 s | 0.00014 km | no | GMAT, with and without |
| Relativity near the planets (each planet's own term) | Psyche in the asteroid belt, a year | 2.1e-05 s | 0.00012 km | no | our engine, with and without |
| The Sun's flattening (J2 2.2e-7, DE440) | Psyche in the asteroid belt, a year | 1.3e-05 s | 0.00024 km | no | our engine, with and without |
| Relativity near the planets (each planet's own term) | Lucy between planets, a year | 1.3e-06 s | 6.8e-05 km | no | our engine, with and without |
| The Sun's flattening (J2 2.2e-7, DE440) | Lucy between planets, a year | 6.2e-07 s | 3.6e-05 km | no | our engine, with and without |
| The Sun's spin dragging space (Lense-Thirring, 1.90e41 kg m2/s) | Psyche in the asteroid belt, a year | 1.3e-06 s | 1.9e-05 km | no | our engine, with and without |
| The Sun's spin dragging space (Lense-Thirring, 1.90e41 kg m2/s) | Lucy between planets, a year | 2e-07 s | 2.6e-06 km | no | our engine, with and without |
