# Maximum county clustering for political districting

Assign each county $i \in C$ to exactly one cluster using $x_{i,j}$ to maximize the number of connected clusters, $\sum_{j \in C} x_{j,j}$. Allocate the $k$ districts among the clusters so that each selected cluster rooted at $j$ receives a positive integer number of districts $y_{j}$ and has a total population between $L y_{j}$ and $U y_{j}$.

- Entry: `county-clustering-districting/0e295d9cac19`; class: Graph problems
- Level: Scenario. Instances are built from a simulated application, following its rules. Counties grow on a grid of tracts from randomly chosen seed tracts, and two counties are neighbors exactly when their tracts share a side. A statewide population fitted to the chosen reference case is spread over the tracts by random rural weights and proximity to randomly placed metro centers, county populations are sums of their tracts, and the district bounds come from the statewide average per district and the chosen tolerance.
- Reference: Shahmizad (2025). [Districting to Maximally Preserve Political Subdivisions](https://openresearch.okstate.edu/server/api/core/bitstreams/efa99f76-69d0-4324-8e65-dfc34520b24f/content).
- Defined by: Shahmizad (2025), [Districting to Maximally Preserve Political Subdivisions](https://openresearch.okstate.edu/server/api/core/bitstreams/efa99f76-69d0-4324-8e65-dfc34520b24f/content). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `case_id` | data | 0 | 0–2 | Reference case. 0 selects Oregon congressional, 1 Oregon State House, and 2 Texas State House. |
| `county_count` | size | 20 | 2–254 | Number of county territories grown on the synthetic tract map. The range includes the Texas benchmark. |
| `deviation_bp` | difficulty | 50 | 50–500 | Allowed deviation on each side of ideal, in basis points, under percentage bounds. Use 50 for the usual congressional setting and 500 for the usual legislative setting. |
| `one_person` | difficulty | True | fixed | Selects the congressional one-person experiment for case 0. Legislative cases use percentage bounds. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 750 variables, and the median solve over 3 seeds takes 13.67 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `county_count=2` | 7 | 15 |
| 0.25 | `county_count=5` | 50 | 60 |
| 0.5 | `county_count=10` | 185 | 187 |
| 0.75 | `county_count=15` | 479 | 395 |
| 1 | `county_count=20` | 812 | 675 |
| 1.5 | `county_count=30` | 1,687 | 1,429 |
| 2 | `county_count=40` | 3,341 | 2,547 |
| 3 | `county_count=60` | 7,844 | 5,553 |
| 4 | `county_count=80` | 13,510 | 9,794 |
| 6 | `county_count=120` | 31,164 | 21,677 |
| 8 | `county_count=160` | 53,883 | 38,108 |
| 12 | `county_count=240` | 123,060 | 85,624 |
| 16 | `county_count=320` | 222,270 | 152,213 |
| 24 | `county_count=480` | 509,004 | 338,938 |

## Generate instances

```bash
python library/generate.py county-clustering-districting --seeds 1-10 --out instances/
python library/generate.py county-clustering-districting --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 1, 'unsolved': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
