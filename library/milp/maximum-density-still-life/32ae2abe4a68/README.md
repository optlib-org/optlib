# Maximum density still life in Conway's Game of Life

Choose which cells are alive ($x_{i,j}=1$) in the square $S$ to maximize the live cell count $\sum_{(i,j) \in S} x_{i,j}$. The pattern must remain unchanged after one update. Each live cell must have two or three live neighbours, and no dead cell, including any cell in the fixed dead ring around $S$, may have exactly three live neighbours.

- Entry: `maximum-density-still-life/32ae2abe4a68`; class: Logic and puzzles
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The side length is the only input: it fixes the square of cells, the ring of dead cells around it and which cells are neighbours. Nothing is random.
- Reference: Smith. [032: Maximum density still life](https://www.csplib.org/Problems/prob032/).
- Defined by: Smith, [032: Maximum density still life](https://www.csplib.org/Problems/prob032/). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `n` | size | 9 | 1–64 | Side length in cells. The range includes the requested benchmark sizes 6 through 20 and the two published example sizes. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 242 variables, and the median solve over 3 seeds takes 80.13 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=1` | 18 | 27 |
| 0.25 | `n=2` | 32 | 48 |
| 0.5 | `n=4` | 72 | 108 |
| 0.75 | `n=7` | 162 | 243 |
| 1 | `n=9` | 242 | 363 |
| 1.5 | `n=14` | 512 | 768 |
| 2 | `n=18` | 800 | 1,200 |
| 3 | `n=27` | 1,682 | 2,523 |
| 4 | `n=36` | 2,888 | 4,332 |
| 6 | `n=54` | 6,272 | 9,408 |
| 8 | `n=72` | 10,952 | 16,428 |
| 12 | `n=108` | 24,200 | 36,300 |
| 16 | `n=144` | 42,632 | 63,948 |
| 24 | `n=216` | 95,048 | 142,572 |
| 32 | `n=288` | 168,200 | 252,300 |
| 48 | `n=432` | 376,712 | 565,068 |

## Generate instances

```bash
python library/generate.py maximum-density-still-life --seeds 1-10 --out instances/
python library/generate.py maximum-density-still-life --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
