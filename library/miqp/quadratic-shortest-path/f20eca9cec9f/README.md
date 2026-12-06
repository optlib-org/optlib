# Quadratic shortest path on a directed grid

Choose a path from the upper-left corner $s$ to the lower-right corner $t$, moving only right or down. Binary variables $x_{e}$ select arcs $e \in E$, and flow balance at each node $v \in V$ ensures they form a single path. Minimize the sum of the cost $c_{e}$ for each selected arc and the charge $w_{e,f}$ for each pair $(e,f) \in P$ whose arcs are both selected.

- Entry: `quadratic-shortest-path/f20eca9cec9f`; class: Network design and telecommunications
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The size sets a square grid with arcs pointing right and down. A fixed number of arc pairs is chosen uniformly at random, and every arc and every chosen pair has a uniform integer cost from 1 to 10.
- Reference: Rostami, Malucelli, Frey, Buchheim (2015). [On the Quadratic Shortest Path Problem](https://optimization-online.org/wp-content/uploads/2015/02/4772.pdf).
- Defined by: Rostami et al. (2015), [On the Quadratic Shortest Path Problem](https://optimization-online.org/wp-content/uploads/2015/02/4772.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `node_budget` | size | 100 | 9–1024 | Maximum number of grid nodes. Use the largest complete square grid within the budget, so n = floor(sqrt(node_budget)). Perfect-square budgets select an exact size. The range spans 3×3 through 32×32 and includes every reported benchmark grid size. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 180 variables, and the median solve over 3 seeds takes 109.76 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `node_budget=12` | 12 | 9 |
| 0.25 | `node_budget=25` | 40 | 25 |
| 0.5 | `node_budget=50` | 84 | 49 |
| 0.75 | `node_budget=75` | 112 | 64 |
| 1 | `node_budget=100` | 180 | 100 |
| 1.5 | `node_budget=150` | 264 | 144 |
| 2 | `node_budget=200` | 364 | 196 |
| 3 | `node_budget=300` | 544 | 289 |
| 4 | `node_budget=400` | 760 | 400 |
| 6 | `node_budget=600` | 1,104 | 576 |
| 8 | `node_budget=800` | 1,512 | 784 |
| 12 | `node_budget=1200` | 2,244 | 1,156 |
| 16 | `node_budget=1600` | 3,120 | 1,600 |
| 24 | `node_budget=2400` | 4,512 | 2,304 |
| 32 | `node_budget=3200` | 6,160 | 3,136 |

## Generate instances

```bash
python library/generate.py quadratic-shortest-path --seeds 1-10 --out instances/
python library/generate.py quadratic-shortest-path --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
