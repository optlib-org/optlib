# Boundary control of the one-dimensional heat equation

Choose the right-end control $u_{i}$ to minimize the weighted sum of squared deviations of terminal temperatures $y_{m,j}$ from targets $g_{j}$ plus a quadratic control penalty weighted by $a$. Temperatures $y_{i,j}$ follow the discretized heat equation from $b_{j}=0$, with an insulated left end and a Robin boundary condition at the right end, where $-1\le u_{i}\le 1$.

- Entry: `parabolic-boundary-control-1d/a7a8c859a3e1`; class: Optimal control and PDE-constrained optimization
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The grid size divides the unit interval and the 1.58 time units into the same number of uniform steps. Each spatial node starts at zero, and the target temperature at position x is 0.5(1 − x²). The control bounds and penalty are fixed, and nothing is random.
- Reference: Mittelmann (2001). [Verification of Second-Order Sufficient Optimality Conditions for Semilinear Elliptic and Parabolic Control Problems](https://plato.asu.edu/ftp/papers/paper90.pdf). Computational Optimization and Applications 20, 93–110.
- Defined by: Mittelmann, [Verification of Second-Order Sufficient Optimality Conditions for Semilinear Elliptic and Parabolic Control Problems](https://plato.asu.edu/ftp/papers/paper90.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `n` | size | 400 | 3–3200 | Number of spatial intervals along the unit rod. Increasing n refines the temperature field and, through m=n, the control trajectory. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 160,800 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=50` | 2,600 | 2,550 |
| 0.25 | `n=100` | 10,200 | 10,100 |
| 0.5 | `n=200` | 40,400 | 40,200 |
| 0.75 | `n=300` | 90,600 | 90,300 |
| 1 | `n=400` | 160,800 | 160,400 |
| 1.5 | `n=600` | 361,200 | 360,600 |
| 2 | `n=800` | 641,600 | 640,800 |
| 3 | `n=1200` | 1,442,400 | 1,441,200 |
| 4 | `n=1600` | 2,563,200 | 2,561,600 |

## Generate instances

```bash
python library/generate.py parabolic-boundary-control-1d --seeds 1-10 --out instances/
python library/generate.py parabolic-boundary-control-1d --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'unsolved': 2}, crosscheck inconclusive, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
