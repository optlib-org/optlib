# Low-rank matrix recovery by nuclear norm minimization

Choose the entries $Z_{i,m+j}$ of the recovered matrix to minimize its nuclear norm, the sum of its singular values. For each $k \in K$, the linear measurement of those entries must equal the observed value $b_k$.

- Entry: `nuclear-norm-matrix-recovery/1e1cb2e191aa`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The hidden square matrix is the product of one random Gaussian factor matrix and the transpose of another. Each observation is either a sum of its entries with independent Gaussian weights or the value of one entry, sampled uniformly without replacement.
- Reference: Recht, Fazel, Parrilo (2007). [Guaranteed Minimum-Rank Solutions of Linear Matrix Equations via Nuclear Norm Minimization](https://arxiv.org/pdf/0706.4138).
- Defined by: Recht et al. (2007), [Guaranteed Minimum-Rank Solutions of Linear Matrix Equations via Nuclear Norm Minimization](https://arxiv.org/pdf/0706.4138). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `additional_side` | size | 14 | 0–40 | Rows and columns added to the requested minimum square side of 20. The resulting side ranges from 20 to 60 and includes both published square benchmark sizes. |
| `measurement_fraction` | difficulty | 0.985 | 0.0–1.0 | Fraction of n² scalar measurements, rounded to the nearest integer with ties upward. Increasing it adds measurement equations. Every integer count from 0 to n² is selectable. |
| `measurement_mode` | other | gaussian | fixed | Task parameter fixed at its supplied value (no validated range was declared) |
| `rank_fraction` | data | 0.82 | 0.0–1.0 | Selects one rank from the complete admissible rank sweep at fixed n and p. If h is the largest admissible rank, choose r = floor(h × rank_fraction + 0.5). |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 2,346 variables, and the median solve over 3 seeds takes 20.07 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `additional_side=2` | 990 | 477 |
| 0.25 | `additional_side=4` | 1,176 | 567 |
| 0.5 | `additional_side=7` | 1,485 | 718 |
| 0.75 | `additional_side=10` | 1,830 | 887 |
| 1 | `additional_side=14` | 2,346 | 1,139 |
| 1.5 | `additional_side=21` | 3,403 | 1,656 |
| 2 | `additional_side=28` | 4,656 | 2,269 |
| 3 | `additional_side=42` | 7,750 | 3,786 |
| 4 | `additional_side=56` | 11,628 | 5,689 |

## Generate instances

```bash
python library/generate.py nuclear-norm-matrix-recovery --seeds 1-10 --out instances/
python library/generate.py nuclear-norm-matrix-recovery --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
