# Semidefinite relaxation of sparse principal component analysis

The model chooses relaxed products of component loadings $X_{i,j}$ to maximize an upper bound on explained variance using the covariances $A_{i,j}$. The entries $X_{i,j}$ form a positive semidefinite matrix with trace one. The sparsity budget $k$ bounds the sum of the absolute values of all entries, relaxing the limit on the number of nonzero loadings.

- Entry: `sparse-pca-relaxation/b8154b9eeaca`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The covariance matrix holds the dot products of the columns of a square matrix of uniform random numbers between 0 and 1, plus 15 at each entry whose row and column are both among the fixed positions 1, 3, 5, 7 and 9 within the matrix dimensions. The sparsity budget can therefore vary while the covariance matrix stays fixed.
- Reference: d’Aspremont, Ghaoui, Jordan, Lanckriet (2006). [A Direct Formulation for Sparse PCA Using Semidefinite Programming](https://arxiv.org/pdf/cs/0406021).
- Defined by: d’Aspremont et al. (2006), [A Direct Formulation for Sparse PCA Using Semidefinite Programming](https://arxiv.org/pdf/cs/0406021). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `budget_level` | difficulty | 6 | 1–10 | Ordered budget setting. At n = 10 it equals k. At other sizes it selects an integer within the scaled budget interval. Increasing it weakly loosens the sparsity constraint while keeping A fixed. |
| `n` | size | 56 | 2–512 | Number of observed variables. Setting n = 10 recovers the order of the Section 6.3 experiment. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 3,136 variables, and the median solve over 3 seeds takes 11.77 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=7` | 49 | 44 |
| 0.25 | `n=14` | 196 | 184 |
| 0.5 | `n=28` | 784 | 758 |
| 0.75 | `n=42` | 1,764 | 1,724 |
| 1 | `n=56` | 3,136 | 3,082 |
| 1.5 | `n=84` | 7,056 | 6,974 |
| 2 | `n=112` | 12,544 | 12,434 |
| 3 | `n=168` | 28,224 | 28,058 |
| 4 | `n=224` | 50,176 | 49,954 |
| 6 | `n=336` | 112,896 | 112,562 |
| 8 | `n=448` | 200,704 | 200,258 |
| 12 | `n=672` | 451,584 | 450,914 |

## Generate instances

```bash
python library/generate.py sparse-pca-relaxation --seeds 1-10 --out instances/
python library/generate.py sparse-pca-relaxation --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
