# Shor relaxation of box-constrained quadratic maximization

The model chooses unit-box coordinates $Y_{0,i}$ and relaxed products $Y_{i,j}$ to maximize a linear function of these entries representing the original quadratic objective. The moment matrix $(Y_{r,s})$ must be positive semidefinite with $Y_{0,0}=1$, and McCormick bounds constrain every relaxed product, including each square $Y_{i,i}$. The optimum gives an upper bound on the original quadratic maximum.

- Entry: `boxqp-shor-rlt/b7433e76a696`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The requested density sets the number of nonzero positions in the upper triangle of the quadratic coefficient matrix; these positions are chosen uniformly at random, filled with uniform nonzero integers from −50 to 50 and mirrored across the diagonal. Each linear coefficient is a uniform integer from −50 to 50, zero included.
- Reference: Qiu, Yıldırım (2024). [On exact and inexact RLT and SDP-RLT relaxations of quadratic programs with box constraints](https://link.springer.com/content/pdf/10.1007/s10898-024-01407-y.pdf).
- Defined by: Qiu and Yıldırım (2024), [On exact and inexact RLT and SDP-RLT relaxations of quadratic programs with box constraints](https://link.springer.com/content/pdf/10.1007/s10898-024-01407-y.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `density_percent` | data | 100 | 1–100 | Target percentage of nonzero independent quadratic coefficients, counting each diagonal or unordered off-diagonal pair once. This changes the objective support. All pairwise constraints apply at every density. |
| `n` | size | 42 | 4–480 | Number of continuous box coordinates. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 4,516 variables, and the median solve over 3 seeds takes 13.31 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=5` | 76 | 56 |
| 0.25 | `n=10` | 276 | 211 |
| 0.5 | `n=21` | 1,156 | 904 |
| 0.75 | `n=32` | 2,641 | 2,081 |
| 1 | `n=42` | 4,516 | 3,571 |
| 1.5 | `n=63` | 10,081 | 8,002 |
| 2 | `n=84` | 17,851 | 14,197 |
| 3 | `n=126` | 40,006 | 31,879 |
| 4 | `n=168` | 70,981 | 56,617 |
| 6 | `n=252` | 159,391 | 127,261 |
| 8 | `n=336` | 283,081 | 226,129 |
| 12 | `n=504` | 636,301 | 508,537 |

## Generate instances

```bash
python library/generate.py boxqp-shor-rlt --seeds 1-10 --out instances/
python library/generate.py boxqp-shor-rlt --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
