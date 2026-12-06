# Multidimensional binary knapsack

Choose which projects $j \in J$ to fund, setting $x_{j}=1$ for each selected project and $x_{j}=0$ otherwise, to maximize total profit $\sum_{j \in J} p_{j}x_{j}$. Each selected project uses $a_{i,j}$ person-days from each team $i \in I$, and each team's total effort must fit within its budget of $b_{i}$ person-days.

- Entry: `multidimensional-knapsack-description/7cf9b4d390ad`; class: Packing, cutting and knapsack
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each item uses every resource: a uniform amount from 30 to 100 of one resource, chosen in rotation, and from 5 to 40 of each other resource. An item's profit is a random integer between 80% and 120% of its total use, and each resource's capacity is a fraction of its total use over all items, set by the instance's position and rounded down to whole units.
- Reference: Beasley (2008). [Multidimensional knapsack problem](https://people.brunel.ac.uk/~mastjjb/jeb/orlib/mknapinfo.html). Encyclopedia of Optimization, 2402–2406.
- Defined by: Beasley, [Multidimensional knapsack problem](https://people.brunel.ac.uk/~mastjjb/jeb/orlib/mknapinfo.html). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `instance_position` | difficulty | 15 | 1–30 | One-based position within a Chu–Beasley-style group. Each successive block of ten positions gives a larger share of each resource's total requested capacity. |
| `num_items` | size | 40 | 4–500 | Number of candidate items. |
| `num_resources` | size | 20 | 2–50 | Number of independently budgeted resources. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 40 variables, and the median solve over 3 seeds takes 16.72 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_items=5`, `num_resources=2` | 5 | 2 |
| 0.25 | `num_items=10`, `num_resources=5` | 10 | 5 |
| 0.5 | `num_items=20`, `num_resources=10` | 20 | 10 |
| 0.75 | `num_items=30`, `num_resources=15` | 30 | 15 |
| 1 | `num_items=40`, `num_resources=20` | 40 | 20 |
| 1.5 | `num_items=60`, `num_resources=30` | 60 | 30 |
| 2 | `num_items=80`, `num_resources=40` | 80 | 40 |
| 3 | `num_items=120`, `num_resources=60` | 120 | 60 |
| 4 | `num_items=160`, `num_resources=80` | 160 | 80 |
| 6 | `num_items=240`, `num_resources=120` | 240 | 120 |
| 8 | `num_items=320`, `num_resources=160` | 320 | 160 |
| 12 | `num_items=480`, `num_resources=240` | 480 | 240 |
| 16 | `num_items=640`, `num_resources=320` | 640 | 320 |
| 24 | `num_items=960`, `num_resources=480` | 960 | 480 |
| 32 | `num_items=1280`, `num_resources=640` | 1,280 | 640 |
| 48 | `num_items=1920`, `num_resources=960` | 1,920 | 960 |
| 64 | `num_items=2560`, `num_resources=1280` | 2,560 | 1,280 |
| 96 | `num_items=3840`, `num_resources=1920` | 3,840 | 1,920 |
| 128 | `num_items=5120`, `num_resources=2560` | 5,120 | 2,560 |
| 192 | `num_items=7680`, `num_resources=3840` | 7,680 | 3,840 |
| 256 | `num_items=10240`, `num_resources=5120` | 10,240 | 5,120 |

## Generate instances

```bash
python library/generate.py multidimensional-knapsack-description --seeds 1-10 --out instances/
python library/generate.py multidimensional-knapsack-description --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'easy': 1, 'medium': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
