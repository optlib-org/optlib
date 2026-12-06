# Continuous concave quadratic knapsack

Choose a continuous quantity $x_{i}$ for each item $i \in I$ to minimize the total concave quadratic cost $\sum_{i \in I} (c_{i}x_{i} - \tfrac{d_{i}}{2}x_{i}^{2})$. Each quantity must satisfy $\ell_{i} \le x_{i} \le u_{i}$, and the total weight must meet the exact target $\sum_{i \in I} a_{i}x_{i} = b$.

- Entry: `concave-knapsack/558ef63a964a`; class: Packing, cutting and knapsack
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each item has quantity bounds 0 and 1, a weight uniform on [1, 2], a linear cost uniform on [0.95, 1.05] and a curvature uniform on [1.9, 2.1]. The required weighted total is the given fill fraction times the sum of the item weights.
- Reference: Moré, Vavasis (1991). [On the solution of concave knapsack problems](https://link.springer.com/content/pdf/10.1007/BF01588800.pdf).
- Defined by: Moré and Vavasis (1991), [On the solution of concave knapsack problems](https://link.springer.com/content/pdf/10.1007/BF01588800.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `fill_fraction` | difficulty | 0.5 | 0.05–0.95 | Fraction of attainable weighted capacity required by the equality. |
| `n` | size | 256 | 1–10000 | Number of distinct items sharing the resource balance. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 256 variables, and the median solve over 3 seeds takes 14.4 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=32` | 32 | 1 |
| 0.25 | `n=64` | 64 | 1 |
| 0.5 | `n=128` | 128 | 1 |
| 0.75 | `n=192` | 192 | 1 |
| 1 | `n=256` | 256 | 1 |
| 1.5 | `n=384` | 384 | 1 |
| 2 | `n=512` | 512 | 1 |
| 3 | `n=768` | 768 | 1 |
| 4 | `n=1024` | 1,024 | 1 |
| 6 | `n=1536` | 1,536 | 1 |
| 8 | `n=2048` | 2,048 | 1 |
| 12 | `n=3072` | 3,072 | 1 |
| 16 | `n=4096` | 4,096 | 1 |
| 24 | `n=6144` | 6,144 | 1 |
| 32 | `n=8192` | 8,192 | 1 |
| 48 | `n=12288` | 12,288 | 1 |
| 64 | `n=16384` | 16,384 | 1 |
| 96 | `n=24576` | 24,576 | 1 |
| 128 | `n=32768` | 32,768 | 1 |
| 192 | `n=49152` | 49,152 | 1 |
| 256 | `n=65536` | 65,536 | 1 |
| 384 | `n=98304` | 98,304 | 1 |
| 512 | `n=131072` | 131,072 | 1 |
| 768 | `n=196608` | 196,608 | 1 |
| 1024 | `n=262144` | 262,144 | 1 |

## Generate instances

```bash
python library/generate.py concave-knapsack --seeds 1-10 --out instances/
python library/generate.py concave-knapsack --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 1, 'hard': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
