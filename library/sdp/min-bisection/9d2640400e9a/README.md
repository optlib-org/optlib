# Semidefinite relaxation of minimum weight graph bisection

The relaxation chooses inner products $X_{i,j}$ between unit vertex vectors to minimize the relaxed cut weight $\frac{1}{2}\sum_{(i,j)\in E} w_{i,j}(1-X_{i,j})$. The entries form a positive semidefinite matrix with $X_{i,i}=1$ for each $i\in V$. The balance constraint $\sum_{i,j\in V}X_{i,j}=0$ requires the vectors to sum to zero, representing the equal sizes of the two sides.

- Entry: `min-bisection/9d2640400e9a`; class: Graph problems
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The number of vertices is even, and the edge count follows G60's ratio of edges to vertices, rounded to the nearest integer. The edges are that many distinct unordered vertex pairs sampled uniformly at random, each of unit weight.
- Reference: Jansson (2005). [Termination and Verification for Ill-Posed Semidefinite Programming Problems](https://optimization-online.org/wp-content/uploads/2005/06/1150.pdf).
- Defined by: Jansson (2005), [Termination and Verification for Ill-Posed Semidefinite Programming Problems](https://optimization-online.org/wp-content/uploads/2005/06/1150.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `vertices_per_side` | size | 192 | 8–3500 | Number of vertices on each side of an integral bisection. The graph has twice this many vertices. The maximum gives the original G60 order. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 73,920 variables, and the median solve over 3 seeds takes 5.8 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `vertices_per_side=24` | 1,176 | 49 |
| 0.25 | `vertices_per_side=48` | 4,656 | 97 |
| 0.5 | `vertices_per_side=96` | 18,528 | 193 |
| 0.75 | `vertices_per_side=144` | 41,616 | 289 |
| 1 | `vertices_per_side=192` | 73,920 | 385 |
| 1.5 | `vertices_per_side=288` | 166,176 | 577 |
| 2 | `vertices_per_side=384` | 295,296 | 769 |
| 3 | `vertices_per_side=576` | 664,128 | 1,153 |
| 4 | `vertices_per_side=768` | 1,180,416 | 1,537 |
| 6 | `vertices_per_side=1152` | 2,655,360 | 2,305 |

## Generate instances

```bash
python library/generate.py min-bisection --seeds 1-10 --out instances/
python library/generate.py min-bisection --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
