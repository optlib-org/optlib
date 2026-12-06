# Sudoku completion by unconstrained binary quadratic optimization

With clues $C$ fixed, each binary variable $z_{i,j,k}$ selects whether to place symbol $k$ in row $i$, column $j$. The model minimizes a quadratic objective that rewards each placement by one and charges $\lambda=3$ for each selected pair in $E$ that assigns two symbols to one cell or repeats a symbol in a row, column or square block.

- Entry: `sudoku-qubo/1325f6ec4073`; class: Logic and puzzles
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. A completed Sudoku pattern has its bands, stacks, rows within bands, columns within stacks and symbols reordered at random, and a uniformly sampled set of cells is kept as clues. The clues and the Sudoku rules decide which placements remain and which pairs conflict, and every conflicting pair has a penalty of 3.
- Reference: Mücke (2024). [A Simple QUBO Formulation of Sudoku](https://arxiv.org/pdf/2403.04816).
- Defined by: Mücke (2024), [A Simple QUBO Formulation of Sudoku](https://arxiv.org/pdf/2403.04816). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `cell_budget` | size | 81 | 16–648 | Maximum number of cells in the puzzle. Use the largest integer n with n⁴ ≤ cell_budget. Board sizes change at 16, 81, 256 and 625 cells, giving block orders 2, 3, 4 and 5. |
| `clue_fraction` | difficulty | 0.31 | 0.125–0.31 | Fraction of cells retained as clues, with the count rounded down. Fewer clues leave more placement decisions free. A fraction of 0.30 gives the paper's example count of 24. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 239 variables, and the median solve over 3 seeds takes 12.4 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `cell_budget=16` | 30 | 0 |
| 0.25 | `cell_budget=20` | 31 | 0 |
| 0.5 | `cell_budget=40` | 29 | 0 |
| 0.75 | `cell_budget=61` | 29 | 0 |
| 1 | `cell_budget=81` | 246 | 0 |
| 1.5 | `cell_budget=122` | 246 | 0 |
| 2 | `cell_budget=162` | 246 | 0 |
| 3 | `cell_budget=243` | 246 | 0 |
| 4 | `cell_budget=324` | 1,221 | 0 |
| 6 | `cell_budget=486` | 1,204 | 0 |
| 8 | `cell_budget=648` | 4,368 | 0 |
| 12 | `cell_budget=972` | 4,395 | 0 |
| 16 | `cell_budget=1296` | 12,576 | 0 |
| 24 | `cell_budget=1944` | 12,458 | 0 |
| 32 | `cell_budget=2592` | 31,171 | 0 |
| 48 | `cell_budget=3888` | 31,084 | 0 |
| 64 | `cell_budget=5184` | 67,369 | 0 |
| 96 | `cell_budget=7776` | 133,854 | 0 |
| 128 | `cell_budget=10368` | 249,018 | 0 |

## Generate instances

```bash
python library/generate.py sudoku-qubo --seeds 1-10 --out instances/
python library/generate.py sudoku-qubo --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
