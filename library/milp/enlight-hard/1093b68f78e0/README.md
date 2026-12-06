# Minimum presses in the EnLight puzzle

On the square board $B$, only the top-left bulb starts lit. Choose which cells to press, with $x_{i,j}=1$ for a press, to minimize the total number of presses $\sum_{(i,j)\in B}x_{i,j}$ and leave every bulb off. Each press toggles the chosen bulb and its immediate horizontal and vertical neighbors, so the top-left bulb must be toggled an odd number of times and every other bulb an even number.

- Entry: `enlight-hard/1093b68f78e0`; class: Logic and puzzles
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The side length fixes the square board, and only the top-left bulb starts on. A press toggles its own bulb and every bulb sharing an edge with it, so the grid fixes the effect of every press. Nothing is random.
- MIPLIB instance: [enlight_hard](https://miplib.zib.de/instance_details_enlight_hard.html)
- Defined by: Zymolka, [EnLight](https://miplib2010.zib.de/contrib/miplib2003-contrib/AdrianZymolka/enlight.txt). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `board_size` | size | 36 | 1–48 | Number of bulbs per side. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 2,592 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `board_size=4` | 32 | 16 |
| 0.25 | `board_size=9` | 162 | 81 |
| 0.5 | `board_size=18` | 648 | 324 |
| 0.75 | `board_size=27` | 1,458 | 729 |
| 1 | `board_size=36` | 2,592 | 1,296 |
| 1.5 | `board_size=54` | 5,832 | 2,916 |
| 2 | `board_size=72` | 10,368 | 5,184 |
| 3 | `board_size=108` | 23,328 | 11,664 |
| 4 | `board_size=144` | 41,472 | 20,736 |
| 6 | `board_size=216` | 93,312 | 46,656 |
| 8 | `board_size=288` | 165,888 | 82,944 |
| 12 | `board_size=432` | 373,248 | 186,624 |

## Generate instances

```bash
python library/generate.py enlight-hard --seeds 1-10 --out instances/
python library/generate.py enlight-hard --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'unsolved': 2}, crosscheck agree, structural fidelity 0.9055.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
