# Peg solitaire with fixed starting and finishing positions

Choose one jump per turn using $x_{j,t}$ so that the hole occupancies $p_{h,t}$ go from the starting pattern $s_{h}$ to the required finishing pattern $f_{h}$ in $T$ turns. Each jump moves a peg from $a_{j}$ over an adjacent peg at $b_{j}$ into the next empty hole $c_{j}$ in the same row or column, removing the jumped peg. The objective is constant at $0$, so any feasible sequence is optimal.

- Entry: `peg-solitaire-a3/ca0e0593fb03`; class: Logic and puzzles
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The arm length fixes the board's shape, and the holes fix every possible jump. Six games, each starting from one random vacancy, are played with random legal jumps, and the positions before and after a selected stretch of play are the puzzle's start and finish.
- MIPLIB instance: [peg-solitaire-a3](https://miplib.zib.de/instance_details_peg-solitaire-a3.html)
- Defined by: Kiyomi and Matsui (2001), [Integer Programming Based Algorithms for Peg Solitaire Problems](https://www.kurims.kyoto-u.ac.jp/~kyodo/kokyuroku/contents/pdf/1185-11.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `arm_length` | size | 1 | 0–16 | Number of grid spacings each of the four arms extends beyond the central 3-by-3 square. Zero gives nine holes, two gives the 37-hole French board, and sixteen gives 205 holes. |
| `jump_budget` | difficulty | 15 | 1–35 | Maximum number of legal jumps used to construct the finish. Increasing it permits endpoints farther apart in peg count. The MILP horizon always comes from the actual endpoints. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,300 variables, and the median solve over 3 seeds takes 11.75 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `arm_length=0` | 93 | 106 |
| 0.75 | `arm_length=1` | 1,300 | 1,340 |
| 1.5 | `arm_length=2` | 1,972 | 2,024 |
| 3 | `arm_length=3` | 2,644 | 2,708 |
| 4 | `arm_length=4` | 3,316 | 3,392 |
| 6 | `arm_length=6` | 4,660 | 4,760 |
| 8 | `arm_length=8` | 6,004 | 6,128 |
| 12 | `arm_length=12` | 8,692 | 8,864 |
| 16 | `arm_length=16` | 11,380 | 11,600 |
| 24 | `arm_length=24` | 16,756 | 17,072 |
| 32 | `arm_length=32` | 22,132 | 22,544 |
| 48 | `arm_length=48` | 32,884 | 33,488 |
| 64 | `arm_length=64` | 43,636 | 44,432 |
| 96 | `arm_length=96` | 65,140 | 66,320 |
| 128 | `arm_length=128` | 86,644 | 88,208 |
| 192 | `arm_length=192` | 129,652 | 131,984 |
| 256 | `arm_length=256` | 172,660 | 175,760 |
| 384 | `arm_length=384` | 258,676 | 263,312 |
| 512 | `arm_length=512` | 344,692 | 350,864 |

## Generate instances

```bash
python library/generate.py peg-solitaire-a3 --seeds 1-10 --out instances/
python library/generate.py peg-solitaire-a3 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'trivial': 1, 'easy': 1}, crosscheck agree, structural fidelity 0.9291.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
