# Semidefinite programming without strict complementarity

Choose a symmetric positive semidefinite matrix with entries $X_{j,k}$ to minimize its trace inner product with the cost matrix $(C_{j,k})$. Each equality $i \in I$ fixes the trace inner product with the dense coefficient matrix $(A_{i,j,k})$ at $b_i$. In the planted optimal pair, the primal matrix and dual slack share a nullspace of dimension half the matrix order.

- Entry: `hard-sdp-no-strict-complementarity/d41bf0a2c85e`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Random orthogonal directions and random positive values build two planted matrices that both vanish on a prescribed set of directions. The first equality comes from those directions and the other equality matrices are random; the first planted matrix sets the equality targets, and the cost is the second plus a randomly weighted sum of the equality matrices.
- Reference: Wei, Wolkowicz (2006). [Generating and Measuring Instances of Hard Semidefinite Programs](https://optimization-online.org/wp-content/uploads/2006/01/1291.pdf).
- Defined by: Wei and Wolkowicz (2006), [Generating and Measuring Instances of Hard Semidefinite Programs](https://optimization-online.org/wp-content/uploads/2006/01/1291.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `constraint_entry_budget` | size | 1900000 | 468–16040000 | Budget for distinct upper-triangular entries across all equality matrices. Scales matrix order, equality count and all three subspace dimensions together. The maximum gives the documented n=400 and m=200. |
| `dual_has_interior_flag` | difficulty | 0 | 0–1 | Selects the ordinary random second equality at 0 or a positive definite second equality matrix guaranteeing dual strict feasibility at 1. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 19,306 variables, and the median solve over 3 seeds takes 5.1 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `constraint_entry_budget=237500` | 4,656 | 48 |
| 0.25 | `constraint_entry_budget=475000` | 7,260 | 60 |
| 0.5 | `constraint_entry_budget=950000` | 11,628 | 76 |
| 0.75 | `constraint_entry_budget=1425000` | 15,576 | 88 |
| 1 | `constraint_entry_budget=1900000` | 19,306 | 98 |
| 1.5 | `constraint_entry_budget=2850000` | 25,200 | 112 |
| 2 | `constraint_entry_budget=3800000` | 29,890 | 122 |
| 3 | `constraint_entry_budget=5700000` | 39,340 | 140 |
| 4 | `constraint_entry_budget=7600000` | 47,586 | 154 |
| 6 | `constraint_entry_budget=11400000` | 63,546 | 178 |
| 8 | `constraint_entry_budget=15200000` | 77,028 | 196 |
| 12 | `constraint_entry_budget=22800000` | 100,576 | 224 |
| 16 | `constraint_entry_budget=30400000` | 121,278 | 246 |
| 24 | `constraint_entry_budget=45600000` | 159,330 | 282 |

## Generate instances

```bash
python library/generate.py hard-sdp-no-strict-complementarity --seeds 1-10 --out instances/
python library/generate.py hard-sdp-no-strict-complementarity --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
