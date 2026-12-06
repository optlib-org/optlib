# Sparse sum of squares relaxation of the chained singular function

The model chooses a positive semidefinite Gram matrix $Q_{k}$ for each overlapping triple $k \in K$ of indeterminates. It maximizes the certified lower bound $-\sum_{k \in K}(Q_{k})_{0,0}$ on the chained quartic polynomial with a small random linear perturbation. Together, the matrices must reproduce the coefficient $c_{m}$ of every nonconstant monomial $m \in M$, including those with zero coefficients.

- Entry: `sparse-sos-chained-polynomial/55e0630ee30a`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each instance repeats a fixed polynomial on overlapping groups of four variables. The reordered chain gives the three-variable cliques and their monomials, and only the linear perturbation coefficients are random, each below 0.00001 in magnitude.
- Reference: Waki, Kim, Kojima, Muramatsu (2004). [Sums of Squares and Semidefinite Programming Relaxations for Polynomial Optimization Problems with Structured Sparsity](https://optimization-online.org/wp-content/uploads/2004/10/988.pdf).
- Defined by: Waki et al. (2004), [Sums of Squares and Semidefinite Programming Relaxations for Polynomial Optimization Problems with Structured Sparsity](https://optimization-online.org/wp-content/uploads/2004/10/988.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `variable_quartets` | size | 250 | 1–2000 | Number of groups of four original variables. Every allowed integer gives a valid dimension n = 4 × variable_quartets. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 54,890 variables, and the median solve over 3 seeds takes 7.25 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `variable_quartets=31` | 6,710 | 2,454 |
| 0.25 | `variable_quartets=62` | 13,530 | 4,934 |
| 0.5 | `variable_quartets=125` | 27,390 | 9,974 |
| 0.75 | `variable_quartets=188` | 41,250 | 15,014 |
| 1 | `variable_quartets=250` | 54,890 | 19,974 |
| 1.5 | `variable_quartets=375` | 82,390 | 29,974 |
| 2 | `variable_quartets=500` | 109,890 | 39,974 |
| 3 | `variable_quartets=750` | 164,890 | 59,974 |
| 4 | `variable_quartets=1000` | 219,890 | 79,974 |
| 6 | `variable_quartets=1500` | 329,890 | 119,974 |
| 8 | `variable_quartets=2000` | 439,890 | 159,974 |
| 12 | `variable_quartets=3000` | 659,890 | 239,974 |

## Generate instances

```bash
python library/generate.py sparse-sos-chained-polynomial --seeds 1-10 --out instances/
python library/generate.py sparse-sos-chained-polynomial --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
