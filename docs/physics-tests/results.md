# Results: engine 0.39.1 against GMAT R2025a

Written 2026-12-31 by `tools/check_engine_gmat.py --record`. Don't edit by hand. What the limits mean and why: [README](README.md).

GMAT was flown again for this record. Every row is our engine against GMAT.

The worst of 40 times along each flight. "app" is the same flight the way the app draws it.

| Flight | Force added | Along the path | Limit | Off the path | Limit | |
|---|---|---|---|---|---|---|
| A quiet year between planets (Lucy, 2026-2027) | sun | < 0.00001 s | 0.001 s | < 0.00001 km | 0.02 km | ok |
| A quiet year between planets (Lucy, 2026-2027) | planets | < 0.00001 s | 0.002 s | < 0.00001 km | 0.04 km | ok |
| A quiet year between planets (Lucy, 2026-2027) | relativity | < 0.00001 s | 0.012 s | 0.000018 km | 0.54 km | ok |
| A quiet year between planets (Lucy, 2026-2027) | sunlight | < 0.00001 s | 0.014 s | 0.000019 km | 0.59 km | ok |
| A quiet year between planets (Lucy, 2026-2027) | app | 0.0042 s | 6 s | 0.053 km | 100 km | ok |
| Parker Solar Probe's closest pass of the Sun (2024-12-24, 6.1 million km from its surface) | sun | < 0.00001 s | 0.001 s | < 0.00001 km | 0.02 km | ok |
| Parker Solar Probe's closest pass of the Sun (2024-12-24, 6.1 million km from its surface) | planets | < 0.00001 s | 0.002 s | < 0.00001 km | 0.04 km | ok |
| Parker Solar Probe's closest pass of the Sun (2024-12-24, 6.1 million km from its surface) | relativity | 0.0019 s | 0.012 s | 0.088 km | 0.54 km | ok |
| Parker Solar Probe's closest pass of the Sun (2024-12-24, 6.1 million km from its surface) | sunlight | 0.0019 s | 0.014 s | 0.088 km | 0.59 km | ok |
| Parker Solar Probe's closest pass of the Sun (2024-12-24, 6.1 million km from its surface) | app | 0.0019 s | 6 s | 0.09 km | 100 km | ok |
| Lucy 360 km above Earth (2022-10-16) | planets | 0.000083 s | 0.01 s | 0.0097 km | 0.2 km | ok |
| Lucy 360 km above Earth (2022-10-16) | relativity | 0.000011 s | 0.02 s | 0.0096 km | 0.4 km | ok |
| Lucy 360 km above Earth (2022-10-16) | shape | 0.0042 s | 1.02 s | 6.8 km | 30.4 km | ok |
| Lucy 360 km above Earth (2022-10-16) | app | 0.022 s | 6 s | 8.9 km | 100 km | ok |
| OSIRIS-REx 17,200 km above Earth (2017-09-22) | planets | 0.000031 s | 0.01 s | 0.00032 km | 0.2 km | ok |
| OSIRIS-REx 17,200 km above Earth (2017-09-22) | shape | 0.00071 s | 1.01 s | 0.028 km | 30.2 km | ok |
| OSIRIS-REx 17,200 km above Earth (2017-09-22) | app | 0.1 s | 6 s | 2.9 km | 100 km | ok |
| BepiColombo 235 km above Mercury (2023-06-19) | planets | 0.000072 s | 0.01 s | 0.0021 km | 0.2 km | ok |
| BepiColombo 235 km above Mercury (2023-06-19) | shape | 0.000018 s | 0.02 s | 0.019 km | 0.4 km | ok |
| BepiColombo 235 km above Mercury (2023-06-19) | app | 0.018 s | 6 s | 1.7 km | 100 km | ok |
| New Horizons 2.3 million km from Jupiter (2007-02-28) | planets | < 0.00001 s | 0.01 s | 0.00005 km | 0.2 km | ok |
| New Horizons 2.3 million km from Jupiter (2007-02-28) | moons | 0.028 s | 0.51 s | 0.82 km | 10.2 km | ok |
| New Horizons 2.3 million km from Jupiter (2007-02-28) | app | 0.01 s | 6 s | 1.7 km | 100 km | ok |
| An ion engine on for 50 of 60 days (Psyche, 2025) | thrust | < 0.00001 s | 0.01 s | < 0.00001 km | 0.2 km | ok |
| An ion engine on for 50 of 60 days (Psyche, 2025) | app | 14.2 s | 6 s | 643.0 km | 100 km | known miss, below |
| One burn of 50 m/s, set by the direction of flight (Psyche, 2025) | kick | < 0.00001 s | 0.001 s | < 0.00001 km | 0.02 km | ok |
| One burn of 50 m/s, set by the direction of flight (Psyche, 2025) | app | 0.00016 s | 6 s | 0.00087 km | 100 km | ok |

**Known misses**

- An ion engine on for 50 of 60 days (Psyche, 2025), app: Beside a thrust switch the app reads the path wrongly between two samples (engine/coastlegs.js, coastSample): a sample at the switch holds the push after it, also for the step before it. The flight itself is right.
