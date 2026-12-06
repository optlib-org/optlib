# Binary quadratic knapsack

Choose which items in $I$ to pack, setting $x_{i}=1$ if item $i$ is selected and $x_{i}=0$ otherwise. Maximize total profit, counting $L_{i}$ for each selected item and $p_{i,j}$ for each pair $(i,j) \in P$ whose items are both selected. The selected items must fit within the knapsack capacity $C$, so $\sum_{i \in I} w_{i} x_{i} \le C$.

- Entry: `quadratic-knapsack/a4d7b3bf1fc8`; class: Packing, cutting and knapsack
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Two random items have weights 2 and 50, and the other weights are uniform from 2 to 50. Item profits are uniform from 1 to 100; a number of distinct unordered pairs set by the chosen density, rounded, is sampled uniformly and given profits from the same range; and the capacity is the greater of 50 and the chosen fraction of the total weight, rounded down.
- Reference: Furini, Traversi (2018). [Theoretical and computational study of several linearisation techniques for Binary Quadratic Problems](https://iris.uniroma1.it/retrieve/e383532e-7dcf-15e8-e053-a505fe0a3de9/Furini_preprint_Theoretical_2019.pdf). Annals of Operations Research 279, 387–411.
- Defined by: Furini and Traversi, [Theoretical and computational study of several linearisation techniques for Binary Quadratic Problems](https://iris.uniroma1.it/retrieve/e383532e-7dcf-15e8-e053-a505fe0a3de9/Furini_preprint_Theoretical_2019.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `capacity_fraction` | difficulty | 0.3 | 0.25–0.9 | Fraction of total available weight used for the capacity, subject to the 50-unit floor. Smaller fractions tighten the capacity. |
| `density_class` | data | 3 | 0–4 | Selects the target pair density. Classes 0, 1, 2, 3, and 4 correspond respectively to 25%, 50%, 75%, 90%, and 100%. Class 3 matches QPLIB_0067. The other four reproduce the cited test-set density settings. |
| `num_items` | size | 52 | 8–640 | Number of distinct items available for selection. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 52 variables, and the median solve over 3 seeds takes 17.27 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_items=8` | 8 | 1 |
| 0.25 | `num_items=13` | 13 | 1 |
| 0.5 | `num_items=26` | 26 | 1 |
| 0.75 | `num_items=39` | 39 | 1 |
| 1 | `num_items=52` | 52 | 1 |
| 1.5 | `num_items=78` | 78 | 1 |
| 2 | `num_items=104` | 104 | 1 |
| 3 | `num_items=156` | 156 | 1 |
| 4 | `num_items=208` | 208 | 1 |
| 6 | `num_items=312` | 312 | 1 |
| 8 | `num_items=416` | 416 | 1 |
| 12 | `num_items=624` | 624 | 1 |
| 16 | `num_items=832` | 832 | 1 |
| 24 | `num_items=1248` | 1,248 | 1 |
| 32 | `num_items=1664` | 1,664 | 1 |
| 48 | `num_items=2496` | 2,496 | 1 |
| 64 | `num_items=3328` | 3,328 | 1 |
| 96 | `num_items=4992` | 4,992 | 1 |

## Generate instances

```bash
python library/generate.py quadratic-knapsack --seeds 1-10 --out instances/
python library/generate.py quadratic-knapsack --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 1, 'hard': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
