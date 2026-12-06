# Cardinality-constrained binary quadratic programming

Choose exactly $m$ items from $I$, with $x_{i}=1$ if item $i$ is selected and $x_{i}=0$ otherwise. Minimize the total cost, counting $c_{i}+Q_{i,i}$ for each selected item $i$ and $Q_{i,j}+Q_{j,i}$ for each pair of selected items $i<j$.

- Entry: `cardinality-bqp/d5811ce91c75`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The generator builds 80 cost matrices over four coefficient ranges and four densities, with uniform costs at the chosen off-diagonal positions, drawn separately for the two directions, and zero diagonal and individual costs. An instance uses one of these matrices and must select a fixed number of indices, the requested fraction of the total, rounded.
- Reference: Lima, Grossmann (2012). [On the solution of 0-1 quadratic programming with cardinality constraints](https://www.minlp.org/problems/prob/166/Problem_statement.pdf).
- Defined by: Lima and Grossmann (2012), [On the solution of 0-1 quadratic programming with cardinality constraints](https://www.minlp.org/problems/prob/166/Problem_statement.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `matrix_family` | data | 15 | 0–15 | Active family index 4b+d, where b indexes BOUNDS and d indexes DENSITIES from zero. |
| `matrix_replicate` | data | 0 | 0–4 | Zero-based index of the active matrix among the five draws in its family. |
| `n` | size | 28 | 6–400 | Number of selectable indices. |
| `selection_fraction` | difficulty | 0.5 | 0.0–1.0 | Fraction selected, rounded to the nearest count with ties upward. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 28 variables, and the median solve over 3 seeds takes 10.63 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=6` | 6 | 1 |
| 0.25 | `n=7` | 7 | 1 |
| 0.5 | `n=14` | 14 | 1 |
| 0.75 | `n=21` | 21 | 1 |
| 1 | `n=28` | 28 | 1 |
| 1.5 | `n=42` | 42 | 1 |
| 2 | `n=56` | 56 | 1 |
| 3 | `n=84` | 84 | 1 |
| 4 | `n=112` | 112 | 1 |
| 6 | `n=168` | 168 | 1 |
| 8 | `n=224` | 224 | 1 |
| 12 | `n=336` | 336 | 1 |
| 16 | `n=448` | 448 | 1 |
| 24 | `n=672` | 672 | 1 |
| 32 | `n=896` | 896 | 1 |
| 48 | `n=1344` | 1,344 | 1 |

## Generate instances

```bash
python library/generate.py cardinality-bqp --seeds 1-10 --out instances/
python library/generate.py cardinality-bqp --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
