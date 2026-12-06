# Steel mill slab design

The mill assigns each order to exactly one slab using $x_{i,s}$ and selects a standard size for each used slab using $y_{s,j}$. It minimizes the total weight of steel cast, $\sum_{s \in S}\sum_{j \in J} a_j y_{s,j}$. On each slab, the combined order weights $w_i$ must fit within the selected capacity $a_j$, and at most $k$ distinct route colours $r_i$ may occur.

- Entry: `steel-mill-slab-design/1cfa2fc328cc`; class: Packing, cutting and knapsack
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each order is one of the 111 reference orders, drawn uniformly with replacement, with its weight and route colour kept together. The 20 allowed slab sizes and the limit of two colours per slab are fixed.
- Reference: Miguel. [038: Steel Mill Slab Design](https://www.csplib.org/Problems/prob038/).
- Defined by: Miguel, [038: Steel Mill Slab Design](https://www.csplib.org/Problems/prob038/). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_orders` | size | 20 | 20–120 | Number of orders in the synthetic mill order book. Each order adds one candidate slab slot. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,140 variables, and the median solve over 3 seeds takes 12.65 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_orders=20` | 1,130 | 849 |
| 1.5 | `num_orders=30` | 2,235 | 1,814 |
| 2 | `num_orders=40` | 3,640 | 3,079 |
| 3 | `num_orders=60` | 7,230 | 6,389 |
| 4 | `num_orders=80` | 12,040 | 10,919 |
| 6 | `num_orders=120` | 24,600 | 22,919 |
| 8 | `num_orders=160` | 40,160 | 37,919 |
| 12 | `num_orders=240` | 82,320 | 78,959 |
| 16 | `num_orders=320` | 136,320 | 131,839 |
| 24 | `num_orders=480` | 281,760 | 275,039 |
| 32 | `num_orders=640` | 478,080 | 469,119 |

## Generate instances

```bash
python library/generate.py steel-mill-slab-design --seeds 1-10 --out instances/
python library/generate.py steel-mill-slab-design --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
