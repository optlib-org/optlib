# Quadratic assignment with tree-structured facility flows

Binary $x_{i,k}$ assigns each facility $i \in I$ to exactly one bay $k \in K$, with each bay used exactly once. The objective minimizes total flow-weighted travel across the facility tree. Each edge $(i,j) \in E$ contributes twice its one-way flow $f_{i,j}$ times the Manhattan distance $d_{k,\ell}$ between the assigned bays.

- Entry: `quadratic-assignment/f8c3797b801d`; class: Covering, partitioning and assignment
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each facility after the first connects to a randomly chosen earlier one, forming a tree, and each tree edge carries a random flow from 1 to 12 in both directions. Locations are points at random offsets in distinct grid cells, and the distance between two locations is their Manhattan distance.
- Reference: Burkard, Çela, Karisch, Rendl. [QAPLIB Problem Instances and Solutions](https://coral.ise.lehigh.edu/data-sets/qaplib/qaplib-problem-instances-and-solutions/).
- Defined by: Burkard et al., [QAPLIB Problem Instances and Solutions](https://coral.ise.lehigh.edu/data-sets/qaplib/qaplib-problem-instances-and-solutions/). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `n` | size | 11 | 2–160 | Number of facilities and number of available plant bays. The minimum permits a positive tree edge and a pair of distinct locations. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 121 variables, and the median solve over 3 seeds takes 31 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=2` | 4 | 4 |
| 0.25 | `n=3` | 9 | 6 |
| 0.5 | `n=6` | 36 | 12 |
| 0.75 | `n=8` | 64 | 16 |
| 1 | `n=11` | 121 | 22 |
| 1.5 | `n=16` | 256 | 32 |
| 2 | `n=22` | 484 | 44 |
| 3 | `n=33` | 1,089 | 66 |
| 4 | `n=44` | 1,936 | 88 |
| 6 | `n=66` | 4,356 | 132 |
| 8 | `n=88` | 7,744 | 176 |
| 12 | `n=132` | 17,424 | 264 |
| 16 | `n=176` | 30,976 | 352 |
| 24 | `n=264` | 69,696 | 528 |

## Generate instances

```bash
python library/generate.py quadratic-assignment --seeds 1-10 --out instances/
python library/generate.py quadratic-assignment --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
