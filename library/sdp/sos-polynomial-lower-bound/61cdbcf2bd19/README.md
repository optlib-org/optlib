# Sum-of-squares lower bound for a polynomial

The model chooses nonnegative scalars $\gamma^{+}$ and $\gamma^{-}$ to maximize the global lower bound $\gamma^{+}-\gamma^{-}$. It also chooses the entries $Q_{j,k}$ of a positive semidefinite Gram matrix so that its sum-of-squares representation matches, coefficient by coefficient, the polynomial after subtracting $\gamma^{+}-\gamma^{-}$.

- Entry: `sos-polynomial-lower-bound/61cdbcf2bd19`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The term budget fixes the number of variables in both constructions. The power-sum option adds five squared differences, each between a sum of powers and its value when all variables equal two; the random option draws each coefficient up to degree nine independently and uniformly from the chosen integer range, drops zero terms and adds each variable's tenth power with coefficient one.
- Reference: Parrilo, Sturmfels (2001). [Minimizing Polynomial Functions](https://arxiv.org/pdf/math/0103170).
- Defined by: Parrilo and Sturmfels (2001), [Minimizing Polynomial Functions](https://arxiv.org/pdf/math/0103170). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `coefficient_radius` | data | 1 | 1–3 | Inclusive integer radius K for the synthetic lower-degree coefficients. Applies when power_sum is false. |
| `polynomial_term_budget` | size | 2007 | 11–24318 | Capacity for candidate terms in the paper's degree-ten family. Select the largest variable count n with C(n+9,9) + n ≤ budget. Both input families use this n. Size changes at complete monomial layers. |
| `power_sum` | data | False | fixed | False selects the paper's seeded polynomial family. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 31,880 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `polynomial_term_budget=251` | 1,598 | 286 |
| 0.25 | `polynomial_term_budget=502` | 1,598 | 286 |
| 0.5 | `polynomial_term_budget=1004` | 8,003 | 1,001 |
| 0.75 | `polynomial_term_budget=1505` | 8,003 | 1,001 |
| 1 | `polynomial_term_budget=2007` | 31,880 | 3,003 |
| 1.5 | `polynomial_term_budget=3010` | 31,880 | 3,003 |
| 2 | `polynomial_term_budget=4014` | 31,880 | 3,003 |
| 3 | `polynomial_term_budget=6021` | 106,955 | 8,008 |
| 4 | `polynomial_term_budget=8028` | 106,955 | 8,008 |
| 6 | `polynomial_term_budget=12042` | 314,030 | 19,448 |
| 8 | `polynomial_term_budget=16056` | 314,030 | 19,448 |
| 12 | `polynomial_term_budget=24084` | 314,030 | 19,448 |
| 16 | `polynomial_term_budget=32112` | 828,830 | 43,758 |

## Generate instances

```bash
python library/generate.py sos-polynomial-lower-bound --seeds 1-10 --out instances/
python library/generate.py sos-polynomial-lower-bound --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
