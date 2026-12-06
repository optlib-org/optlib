# Peaceably coexisting armies of queens

Choose black queen placements $b_{i,j}$ and white queen placements $w_{i,j}$ on an $n \times n$ chessboard to maximize the common army size $q$. Opposing queens cannot share a square, row, column or diagonal. Queens of the same color may attack one another.

- Entry: `peaceable-armies-of-queens/868e276e1574`; class: Logic and puzzles
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The board size fixes the instance. Opposing queens cannot share a square, row, column or diagonal, so the board's geometry fixes every conflict, and nothing is random.
- Reference: Akgün. [110: Peaceably Co-existing Armies of Queens](https://www.csplib.org/Problems/prob110/).
- Defined by: Akgün, [110: Peaceably Co-existing Armies of Queens](https://www.csplib.org/Problems/prob110/). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `n` | size | 7 | 1–64 | Board side length in squares. The range includes the requested 6 through 14, smaller boundary cases, and larger scaling instances. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 99 variables, and the median solve over 3 seeds takes 22.08 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=1` | 3 | 3 |
| 0.25 | `n=2` | 9 | 18 |
| 0.5 | `n=4` | 33 | 170 |
| 0.75 | `n=5` | 51 | 347 |
| 1 | `n=7` | 99 | 1,003 |
| 1.5 | `n=10` | 201 | 3,042 |
| 2 | `n=14` | 393 | 8,570 |
| 3 | `n=21` | 883 | 29,563 |
| 4 | `n=28` | 1,569 | 70,842 |
| 6 | `n=42` | 3,529 | 241,698 |
| 8 | `n=56` | 6,273 | 576,018 |
| 12 | `n=84` | 14,113 | 1,954,570 |
| 16 | `n=112` | 25,089 | 4,645,538 |
| 24 | `n=168` | 56,449 | 15,720,882 |

## Generate instances

```bash
python library/generate.py peaceable-armies-of-queens --seeds 1-10 --out instances/
python library/generate.py peaceable-armies-of-queens --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
