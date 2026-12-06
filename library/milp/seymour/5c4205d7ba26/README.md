# Minimum set cover for local patterns in the four-color problem

Choose local patterns from the catalogue $J$ to minimize the number selected, $\sum_{j \in J} x_{j}$, where $x_{j}=1$ if pattern $j$ is selected and $0$ otherwise. Each case $i \in I$ is a segment of an atlas of patterns and requires at least one of its patterns $C_{i}$ to be selected, so $\sum_{j \in C_{i}} x_{j} \ge 1$.

- Entry: `seymour/5c4205d7ba26`; class: Covering, partitioning and assignment
- Level: Imitation. Instances copy the structure and statistics of an existing instance, or the problem has no available source. No available source defines the problem behind seymour: Robertson, Sanders, Seymour and Thomas show that every internally 6-connected triangulation contains one of their 633 configurations, but not that these are the columns of seymour or that the instance minimizes their number, and MIPLIB reports only its 1,372 variables and 4,944 constraints, 4,542 of them set covering. Instances copy the structure of the original, with its groups of variables and rows in the same proportions, and their selectable objects and rows follow that instance, since no source identifies them.
- MIPLIB instance: [seymour](https://miplib.zib.de/instance_details_seymour.html)
- Defined by: [MIPLIB 2017 instance seymour](https://miplib.zib.de/instance_details_seymour.html). The original instance itself: no retrieved source states the problem, so its structure defines it.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `extra_alternatives` | difficulty | 0 | -2–4 | Change in the number of alternative patterns encountered by a many-pattern case, subject to its geometric limits of 3 and 19. Increasing this value loosens coverage for a fixed start and direction. |
| `patterns` | size | 1372 | 76–10976 | Number of distinct candidate wheel patterns. The atlas area and the number of cases grow with this catalogue. |

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `patterns=172` | 172 | 620 |
| 0.25 | `patterns=343` | 343 | 1,236 |
| 0.5 | `patterns=686` | 686 | 2,471 |
| 0.75 | `patterns=1029` | 1,029 | 3,708 |
| 1 | `patterns=1372` | 1,372 | 4,944 |
| 1.5 | `patterns=2058` | 2,058 | 7,417 |
| 2 | `patterns=2744` | 2,744 | 9,888 |
| 3 | `patterns=4116` | 4,116 | 14,832 |
| 4 | `patterns=5488` | 5,488 | 19,776 |
| 6 | `patterns=8232` | 8,232 | 29,664 |
| 8 | `patterns=10976` | 10,976 | 39,552 |
| 12 | `patterns=16464` | 16,464 | 59,328 |
| 16 | `patterns=21952` | 21,952 | 79,104 |

## Generate instances

```bash
python library/generate.py seymour --seeds 1-10 --out instances/
python library/generate.py seymour --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.9997.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
