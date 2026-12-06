# Capacitated cross-dock door assignment

Assign each origin $m \in M$ to exactly one inbound door $i \in I$ using $x_{m,i}$ and each destination $n \in N$ to exactly one outbound door $j \in J$ using $y_{n,j}$. Minimize total travel distance by weighting each assigned door pair’s distance $d_{i,j}$ by its origin-to-destination trip count $w_{m,n}$. Total assigned volume must fit within each inbound capacity $S_i$ and each outbound capacity $R_j$.

- Entry: `crossdock-door-assignment/a51cc6e554cf`; class: Location and layout
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Origin–destination pairs are selected at random, covering every origin and destination and at least a quarter of all pairs, and each selected pair has 10 to 50 trips. Trip totals give each origin's volume and each destination's demand, every door's capacity is the average volume per door on its side plus the chosen percentage, and the distance between two doors is eight units plus the difference of their positions along the dock.
- Reference: Guignard, Hahn, Pessoa, Silva (2012). [Algorithms for the Cross-dock Door Assignment Problem](https://optimization-online.org/wp-content/uploads/2012/06/3509.pdf).
- Defined by: Guignard et al. (2012), [Algorithms for the Cross-dock Door Assignment Problem](https://optimization-online.org/wp-content/uploads/2012/06/3509.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_origins` | size | 13 | 4–120 | Number of origins and, equally, destinations served by the dock. The smallest profile has four origins, four destinations and two doors on each side. |
| `slack_level` | difficulty | 3 | 0–4 | Index into the ordered capacity slack percentages [5, 10, 15, 20, 30]. Increasing the level loosens capacity on both sides while preserving the freight and layout for a fixed size and seed. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 156 variables, and the median solve over 3 seeds takes 98.19 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_origins=4` | 16 | 12 |
| 0.5 | `num_origins=6` | 36 | 18 |
| 0.75 | `num_origins=10` | 100 | 30 |
| 1 | `num_origins=13` | 156 | 38 |
| 1.5 | `num_origins=20` | 400 | 60 |
| 2 | `num_origins=26` | 520 | 72 |
| 3 | `num_origins=39` | 780 | 98 |
| 4 | `num_origins=52` | 1,040 | 124 |
| 6 | `num_origins=78` | 1,560 | 176 |
| 8 | `num_origins=104` | 2,080 | 228 |
| 12 | `num_origins=156` | 3,120 | 332 |
| 16 | `num_origins=208` | 4,160 | 436 |
| 24 | `num_origins=312` | 6,240 | 644 |
| 32 | `num_origins=416` | 8,320 | 852 |
| 48 | `num_origins=624` | 12,480 | 1,268 |
| 64 | `num_origins=832` | 16,640 | 1,684 |

## Generate instances

```bash
python library/generate.py crossdock-door-assignment --seeds 1-10 --out instances/
python library/generate.py crossdock-door-assignment --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
