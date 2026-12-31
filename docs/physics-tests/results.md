# Results: engine 0.42.0 against GMAT R2025a

Written 2026-12-31 by `tools/check_engine_gmat.py --record`. Don't edit by hand. What the limits mean and why: [README](README.md).

GMAT was flown again for this record. Every row is our engine against GMAT.

The worst of 40 times along each flight. "app" is the same flight the way the app draws it.

GMAT has no drag of sunlight on a moving craft (Poynting-Robertson, in our engine since 0.42.0), so ours is off in every row, "app" too. It is checked against published orbit-decay rates instead (`tools/check_engine_nbody.py`, check 34).

| Flight | Force added | Along the path | Limit | Off the path | Limit | |
|---|---|---|---|---|---|---|
| A quiet year between planets (Lucy, 2026-2027) | sun | < 0.00001 s | 0.001 s | < 0.00001 km | 0.02 km | ok |
| A quiet year between planets (Lucy, 2026-2027) | planets | < 0.00001 s | 0.002 s | < 0.00001 km | 0.04 km | ok |
| A quiet year between planets (Lucy, 2026-2027) | relativity | < 0.00001 s | 0.012 s | 0.000017 km | 0.54 km | ok |
| A quiet year between planets (Lucy, 2026-2027) | sunlight | < 0.00001 s | 0.014 s | 0.000013 km | 0.59 km | ok |
| A quiet year between planets (Lucy, 2026-2027) | app | 0.0042 s | 6 s | 0.053 km | 100 km | ok |
| Parker Solar Probe's closest pass of the Sun (2024-12-24, 6.1 million km from its surface) | sun | < 0.00001 s | 0.001 s | < 0.00001 km | 0.02 km | ok |
| Parker Solar Probe's closest pass of the Sun (2024-12-24, 6.1 million km from its surface) | planets | < 0.00001 s | 0.002 s | < 0.00001 km | 0.04 km | ok |
| Parker Solar Probe's closest pass of the Sun (2024-12-24, 6.1 million km from its surface) | relativity | 0.0019 s | 0.012 s | 0.088 km | 0.54 km | ok |
| Parker Solar Probe's closest pass of the Sun (2024-12-24, 6.1 million km from its surface) | sunlight | 0.0019 s | 0.014 s | 0.088 km | 0.59 km | ok |
| Parker Solar Probe's closest pass of the Sun (2024-12-24, 6.1 million km from its surface) | app | 0.0019 s | 6 s | 0.09 km | 100 km | ok |
| Lucy 360 km above Earth (2022-10-16) | planets | < 0.00001 s | 0.01 s | 0.0078 km | 0.2 km | ok |
| Lucy 360 km above Earth (2022-10-16) | relativity | 0.000031 s | 0.02 s | 0.0043 km | 0.4 km | ok |
| Lucy 360 km above Earth (2022-10-16) | field | 0.00052 s | 0.12 s | 0.097 km | 3.4 km | ok |
| Lucy 360 km above Earth (2022-10-16) | app | 0.027 s | 6 s | 5.3 km | 100 km | ok |
| OSIRIS-REx 17,200 km above Earth (2017-09-22) | planets | < 0.00001 s | 0.01 s | 0.000019 km | 0.2 km | ok |
| OSIRIS-REx 17,200 km above Earth (2017-09-22) | field | 0.00015 s | 0.11 s | 0.0085 km | 3.2 km | ok |
| OSIRIS-REx 17,200 km above Earth (2017-09-22) | app | 0.1 s | 6 s | 2.9 km | 100 km | ok |
| Psyche 4,600 km above Mars (2026-05-15) | planets | 0.000018 s | 0.01 s | 0.00068 km | 0.2 km | ok |
| Psyche 4,600 km above Mars (2026-05-15) | field | 0.00054 s | 0.11 s | 0.03 km | 3.2 km | ok |
| Psyche 4,600 km above Mars (2026-05-15) | app | 0.038 s | 6 s | 1.6 km | 100 km | ok |
| BepiColombo 550 km above Venus (2021-08-10) | planets | 0.000039 s | 0.01 s | 0.0014 km | 0.2 km | ok |
| BepiColombo 550 km above Venus (2021-08-10) | field | 0.000026 s | 0.11 s | 0.0018 km | 3.2 km | ok |
| BepiColombo 550 km above Venus (2021-08-10) | app | 0.071 s | 6 s | 8.1 km | 100 km | ok |
| BepiColombo 235 km above Mercury (2023-06-19) | planets | 0.000087 s | 0.01 s | 0.003 km | 0.2 km | ok |
| BepiColombo 235 km above Mercury (2023-06-19) | shape | 0.000045 s | 0.02 s | 0.018 km | 0.4 km | ok |
| BepiColombo 235 km above Mercury (2023-06-19) | app | 0.018 s | 6 s | 1.7 km | 100 km | ok |
| New Horizons 2.3 million km from Jupiter (2007-02-28) | planets | < 0.00001 s | 0.01 s | 0.00007 km | 0.2 km | ok |
| New Horizons 2.3 million km from Jupiter (2007-02-28) | moons | 0.028 s | 0.51 s | 0.82 km | 10.2 km | ok |
| New Horizons 2.3 million km from Jupiter (2007-02-28) | app | 0.01 s | 6 s | 1.7 km | 100 km | ok |
| An ion engine on for 50 of 60 days (Psyche, 2025) | thrust | < 0.00001 s | 0.01 s | < 0.00001 km | 0.2 km | ok |
| An ion engine on for 50 of 60 days (Psyche, 2025) | app | 0.00015 s | 6 s | 0.021 km | 100 km | ok |
| One burn of 50 m/s, set by the direction of flight (Psyche, 2025) | kick | < 0.00001 s | 0.001 s | < 0.00001 km | 0.02 km | ok |
| One burn of 50 m/s, set by the direction of flight (Psyche, 2025) | app | 0.00016 s | 6 s | 0.00087 km | 100 km | ok |
