# Convex quadratic multidimensional knapsack

Choose which items $j \in J$ to select, with $x_{j}=1$ for a selected item and $x_{j}=0$ otherwise. Minimize total cost, combining linear costs $c_{j}$ and a convex quadratic term with coefficients $Q_{j,k}$ that account for interactions between selections. For each resource $i \in I$, total consumption must satisfy $\sum_{j \in J} w_{i,j} x_{j} \le f_{i}$.

- Entry: `binary-convex-qp-multiknapsack/c75cb7f6e5db`; class: Packing, cutting and knapsack
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Item weights and linear costs are random, and the quadratic cost matrix is built from random positive eigenvalues, 31 of them when the parameters match the QPLIB_10056 profile. Each resource capacity is a fixed fraction of the total weight of all items for that resource.
- Reference: Bonami, Lodi, Zarpellon (2017). [Learning a classification of mixed-integer quadratic programming problems](https://www.gerad.ca/papers/G-2017-106.pdf).
- Defined by: Bonami et al. (2017), [Learning a classification of mixed-integer quadratic programming problems](https://www.gerad.ca/papers/G-2017-106.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `capacity_fraction` | difficulty | 0.25 | 0.25–0.85 | Available fraction of each resource total. |
| `density_level` | difficulty | 5 | 1–5 | Target density in fifths for both the full symmetric Hessian and the linear cost vector. |
| `num_items` | size | 80 | 12–1400 | Number of selectable items. |
| `num_resources` | size | 8 | 1–40 | Number of knapsack resources. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 80 variables, and the median solve over 3 seeds takes 40.5 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_items=12`, `num_resources=1` | 12 | 1 |
| 0.25 | `num_items=20`, `num_resources=2` | 20 | 2 |
| 0.5 | `num_items=40`, `num_resources=4` | 40 | 4 |
| 0.75 | `num_items=60`, `num_resources=6` | 60 | 6 |
| 1 | `num_items=80`, `num_resources=8` | 80 | 8 |
| 1.5 | `num_items=120`, `num_resources=12` | 120 | 12 |
| 2 | `num_items=160`, `num_resources=16` | 160 | 16 |
| 3 | `num_items=240`, `num_resources=24` | 240 | 24 |
| 4 | `num_items=320`, `num_resources=32` | 320 | 32 |
| 6 | `num_items=480`, `num_resources=48` | 480 | 48 |
| 8 | `num_items=640`, `num_resources=64` | 640 | 64 |
| 12 | `num_items=960`, `num_resources=96` | 960 | 96 |
| 16 | `num_items=1280`, `num_resources=128` | 1,280 | 128 |
| 24 | `num_items=1920`, `num_resources=192` | 1,920 | 192 |
| 32 | `num_items=2560`, `num_resources=256` | 2,560 | 256 |
| 48 | `num_items=3840`, `num_resources=384` | 3,840 | 384 |

## Generate instances

```bash
python library/generate.py binary-convex-qp-multiknapsack --seeds 1-10 --out instances/
python library/generate.py binary-convex-qp-multiknapsack --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
