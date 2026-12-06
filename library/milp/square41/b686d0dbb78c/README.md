# Tiling a square with the fewest smaller integer-sided squares

On an $n \times n$ grid, choose placements $x_{i,j,h}$ to minimize the number of tiles, where each selected square starts at cell $(i,j) \in G$ and has integer side length $h \in H = \{1,\ldots,n-1\}$. Each tile must fit inside the board, and every cell $(r,c) \in G$ must be covered exactly once. Tile sizes may repeat.

- Entry: `square41/b686d0dbb78c`; class: Packing, cutting and knapsack
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The board is the largest square whose legal placements all fit within the placement budget. For each cell, every smaller integer-sided square that fits with its upper-left corner there is a placement. Nothing is random.
- MIPLIB instance: [square41](https://miplib.zib.de/instance_details_square41.html)
- Defined by: Kurz (2012), [Squaring the Square with Integer Linear Programming](https://www.jstage.jst.go.jp/article/ipsjjip/20/3/20_680/_pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `placement_budget` | size | 1784 | 4–51038 | Target maximum number of legal placements on a complete board. Choose the largest integer n with P(n) = n(n+1)(2n+1)/6 − 1 ≤ placement_budget. Setting the budget to P(41) = 23,820 gives the reference side. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 4,624 variables, and the median solve over 3 seeds takes 23.49 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `placement_budget=223` | 448 | 309 |
| 0.25 | `placement_budget=446` | 900 | 616 |
| 0.5 | `placement_budget=892` | 2,028 | 1,379 |
| 0.75 | `placement_budget=1338` | 3,150 | 2,136 |
| 1 | `placement_budget=1784` | 4,624 | 3,129 |
| 1.5 | `placement_budget=2676` | 6,498 | 4,390 |
| 2 | `placement_budget=3568` | 8,820 | 5,951 |
| 3 | `placement_budget=5352` | 13,248 | 8,925 |
| 4 | `placement_budget=7136` | 18,954 | 12,754 |
| 6 | `placement_budget=10704` | 28,830 | 19,376 |
| 8 | `placement_budget=14272` | 38,148 | 25,620 |
| 12 | `placement_budget=21408` | 57,798 | 38,780 |
| 16 | `placement_budget=28544` | 77,658 | 52,074 |
| 24 | `placement_budget=42816` | 115,248 | 77,225 |

## Generate instances

```bash
python library/generate.py square41 --seeds 1-10 --out instances/
python library/generate.py square41 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
