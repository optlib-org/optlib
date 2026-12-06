# Cardinality-constrained standard quadratic programming

Assign nonnegative weights $x_{i}$ summing to one across coordinates in $I$ to minimize a quadratic cost with coefficients $q_{i,j}$. Binary indicators $z_{i}$ select at most $k$ coordinates, and $x_{i} \le z_{i}$ allows positive weight only on selected coordinates.

- Entry: `sparse-standard-quadratic-program/dec4822d4d02`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. A random set of coordinates gets positive random weights summing to one, and a symmetric cost matrix is built around those weights from random spectral data and class-specific matrix blocks. The sparsity limit is a rounded fraction of the number of chosen coordinates, so the planted optimum uses more coordinates than the sparse problem allows.
- Reference: Bomze, Peng, Qiu, Yıldırım (2024). [Tighter yet more tractable relaxations and nontrivial instance generation for sparse standard quadratic optimization](https://arxiv.org/pdf/2406.01239).
- Defined by: Bomze et al. (2024), [Tighter yet more tractable relaxations and nontrivial instance generation for sparse standard quadratic optimization](https://arxiv.org/pdf/2406.01239). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `limit_quarters` | difficulty | 2 | 1–3 | Cardinality budget as a fraction of the planted support size, in quarters before rounding. Smaller values tighten the budget. |
| `matrix_class` | data | 2 | 1–3 | Selects the experimental matrix construction. Values 1, 2 and 3 select PSD, SPN and COP, respectively. |
| `n` | size | 34 | 19–400 | Number of candidate coordinates. Even at the smallest size, every support setting leaves at least five coordinates for the COP construction. |
| `support_quarters` | data | 2 | 1–3 | Size of the planted full-simplex support as a fraction of n, in quarters before rounding. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 68 variables, and the median solve over 3 seeds takes 25.49 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=19` | 38 | 21 |
| 0.75 | `n=26` | 52 | 28 |
| 1 | `n=34` | 68 | 36 |
| 1.5 | `n=51` | 102 | 53 |
| 2 | `n=68` | 136 | 70 |
| 3 | `n=102` | 204 | 104 |
| 4 | `n=136` | 272 | 138 |
| 6 | `n=204` | 408 | 206 |
| 8 | `n=272` | 544 | 274 |
| 12 | `n=408` | 816 | 410 |
| 16 | `n=544` | 1,088 | 546 |
| 24 | `n=816` | 1,632 | 818 |
| 32 | `n=1088` | 2,176 | 1,090 |
| 48 | `n=1632` | 3,264 | 1,634 |
| 64 | `n=2176` | 4,352 | 2,178 |
| 96 | `n=3264` | 6,528 | 3,266 |
| 128 | `n=4352` | 8,704 | 4,354 |

## Generate instances

```bash
python library/generate.py sparse-standard-quadratic-program --seeds 1-10 --out instances/
python library/generate.py sparse-standard-quadratic-program --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
