# One-dimensional cutting stock

Assign demanded pieces of lengths $L_p$ to rolls so that every piece is cut from exactly one roll, and minimize the number of rolls opened, $\sum_{r=0}^{R-1} y_r$. Each opened roll $y_r$ has capacity equal to the stock length $c$, and the total length of pieces assigned to a roll cannot exceed that capacity.

- Entry: `cutting-stock-description/f2a027b9e05b`; class: Packing, cutting and knapsack
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Item lengths and demands are uniform random integers within the given ranges, with lengths capped by the stock length, and a first-fit decreasing heuristic computes the roll count and a feasible assignment from them.
- Reference: Kantorovich (1960). [Mathematical methods of organizing and planning production](https://doi.org/10.1287/mnsc.6.4.366). Management Science 6, 366–422.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `demand_high` | difficulty | 9 | 1–20 | Maximum demand per item type |
| `demand_low` | difficulty | 7 | 1–10 | Minimum demand per item type |
| `max_item_length` | difficulty | 66 | 1–200 | Maximum item length (must be <= stock_length) |
| `min_item_length` | difficulty | 26 | 1–100 | Minimum item length (must be <= stock_length and <= max_item_length) |
| `num_items` | size | 11 | 1–50 | Number of distinct item types |
| `roll_slack` | data | 0 | 0–50 | Extra length available per roll beyond total item length in planned assignment; helps FFD succeed |
| `stock_length` | size | 100 | 20–1000 | Length of each stock roll |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 4,042 variables, and the median solve over 3 seeds takes 24.22 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_items=1`, `stock_length=20` | 73 | 23 |
| 0.25 | `num_items=3`, `stock_length=25` | 576 | 69 |
| 0.5 | `num_items=6`, `stock_length=50` | 2,451 | 146 |
| 0.75 | `num_items=8`, `stock_length=75` | 2,866 | 151 |
| 1 | `num_items=11`, `stock_length=100` | 3,845 | 173 |
| 1.5 | `num_items=16`, `stock_length=150` | 5,420 | 211 |
| 2 | `num_items=22`, `stock_length=200` | 7,371 | 256 |
| 3 | `num_items=33`, `stock_length=300` | 11,276 | 350 |
| 4 | `num_items=44`, `stock_length=400` | 15,555 | 449 |
| 6 | `num_items=66`, `stock_length=600` | 22,806 | 625 |
| 8 | `num_items=88`, `stock_length=800` | 29,736 | 790 |
| 12 | `num_items=132`, `stock_length=1200` | 45,150 | 1,134 |
| 16 | `num_items=176`, `stock_length=1600` | 57,318 | 1,478 |
| 24 | `num_items=264`, `stock_length=2400` | 85,772 | 2,172 |
| 32 | `num_items=352`, `stock_length=3200` | 115,702 | 2,902 |
| 48 | `num_items=528`, `stock_length=4800` | 174,291 | 4,331 |
| 64 | `num_items=704`, `stock_length=6400` | 231,978 | 5,738 |
| 96 | `num_items=1056`, `stock_length=9600` | 348,254 | 8,574 |

## Generate instances

```bash
python library/generate.py cutting-stock-description --seeds 1-10 --out instances/
python library/generate.py cutting-stock-description --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'trivial': 1, 'hard': 1}, crosscheck agree, structural fidelity None.
- Evaluation on new seeds: valid True, non-trivial True, agrees with an independent model True.

## Provenance

- Written with the OPTLIB workflow 0.1.0.
- Added 2026-11-18.
