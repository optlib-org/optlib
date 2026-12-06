# Partial Latin square extension

Choose which empty cells to fill and which symbols to place in them, maximizing the number of newly filled cells while preserving all given entries. For each eligible placement $(i,j,k) \in E$, the binary variable $x_{i,j,k}$ records whether symbol $k$ is placed in cell $(i,j)$. Each cell may hold at most one symbol, and each symbol may appear at most once in each row and each column.

- Entry: `partial-latin-square-extension/6e9380a84245`; class: Logic and puzzles
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The QC scheme places random legal symbols in empty cells; the QWH scheme permutes the rows, columns and symbols of a cyclic Latin square at random and keeps a random subset of the prescribed size. In both, the entries kept decide which additions are legal.
- Reference: Haraguchi (2015). [An Efficient Local Search for Partial Latin Square Extension Problem](https://arxiv.org/pdf/1405.2571).
- Defined by: Haraguchi (2015), [An Efficient Local Search for Partial Latin Square Extension Problem](https://arxiv.org/pdf/1405.2571). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `n` | size | 21 | 2–128 | Grid order and number of symbols. |
| `r` | difficulty | 0.54 | 0.3–0.8 | Fraction of cells preassigned before rounding the count down. |
| `scheme` | other | QC | fixed | Task parameter fixed at its supplied value (no validated range was declared) |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,034 variables, and the median solve over 3 seeds takes 20.41 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=3` | 7 | 15 |
| 0.25 | `n=5` | 17 | 32 |
| 0.5 | `n=10` | 120 | 134 |
| 0.75 | `n=16` | 475 | 351 |
| 1 | `n=21` | 1,035 | 607 |
| 1.5 | `n=32` | 3,405 | 1,415 |
| 2 | `n=42` | 7,627 | 2,436 |
| 3 | `n=63` | 25,266 | 5,478 |
| 4 | `n=84` | 59,273 | 9,738 |
| 6 | `n=126` | 199,355 | 21,909 |
| 8 | `n=168` | 468,519 | 38,952 |

## Generate instances

```bash
python library/generate.py partial-latin-square-extension --seeds 1-10 --out instances/
python library/generate.py partial-latin-square-extension --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
