# Higher-order convex least squares regression

Choose fitted values $x_{i}$ on a uniform grid to minimize $\frac{1}{2}\sum_{i\in I}(x_{i}-c_{i})^{2}$ for observations $c_{i}$. The order-$k$ forward difference must be nonnegative on every consecutive window of $k+1$ samples. For $k=1$, the fit is nondecreasing, and for $k=2$, successive increments are nondecreasing, giving a convex fit.

- Entry: `k-convex-regression/d1e904077b52`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Sample points are evenly spaced from 0 to 1, and each observation is the square root of its location plus 0.1 times the sine of its one-based index, in radians. The difference order fixes the width of every consecutive window, and nothing is random.
- Reference: Gould (1994). [LISWET1](https://bitbucket.org/optrove/sif/raw/master/LISWET1.SIF).
- Defined by: Gould (1994), [LISWET1](https://bitbucket.org/optrove/sif/raw/master/LISWET1.SIF). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `k` | other | 4 | 1–6 | Order of the shape restriction. Order 1 requires nondecreasing fitted values. Order 2 requires nondecreasing first differences. Orders 1 through 6 appear among the SIF configurations. |
| `n` | size | 40000 | 1–80000 | Number of difference windows. Increasing n at fixed k adds sample points and refines the observation grid on [0,1]. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 40,004 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=5000` | 5,004 | 5,000 |
| 0.25 | `n=10000` | 10,004 | 10,000 |
| 0.5 | `n=20000` | 20,004 | 20,000 |
| 0.75 | `n=30000` | 30,004 | 30,000 |
| 1 | `n=40000` | 40,004 | 40,000 |
| 1.5 | `n=60000` | 60,004 | 60,000 |
| 2 | `n=80000` | 80,004 | 80,000 |
| 3 | `n=120000` | 120,004 | 120,000 |
| 4 | `n=160000` | 160,004 | 160,000 |
| 6 | `n=240000` | 240,004 | 240,000 |
| 8 | `n=320000` | 320,004 | 320,000 |

## Generate instances

```bash
python library/generate.py k-convex-regression --seeds 1-10 --out instances/
python library/generate.py k-convex-regression --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
