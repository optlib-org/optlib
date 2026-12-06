# Three-dimensional bin packing with upright boxes in one container

Choose lower-corner coordinates $p_{i,a}$ and a horizontal orientation $r_i$ for each box $i \in I$. The objective is constant, so any packing is optimal if all boxes stay upright and inside the container and each pair is separated along at least one axis $a \in A$. Boxes may touch.

- Entry: `fhnw-binpack4-4/a1d364a6dce3`; class: Packing, cutting and knapsack
- Level: Imitation. Instances copy the structure and statistics of an existing instance, or the problem has no available source. No available source defines the problem behind fhnw-binpack4-4: MIPLIB records a feasibility instance with additional packing constraints it does not identify, and the packing papers define other variants. Instances copy the structure of the original, with its groups of variables and rows in the same proportions, and their objects follow that instance, since no source states the conditions they must meet.
- MIPLIB instance: [fhnw-binpack4-4](https://miplib.zib.de/instance_details_fhnw-binpack4-4.html)
- Defined by: [MIPLIB 2017 instance fhnw-binpack4-4](https://miplib.zib.de/instance_details_fhnw-binpack4-4.html). The original instance itself: no retrieved source states the problem, so its structure defines it.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `boxes_count` | size | 12 | 2–96 | Number of individual boxes in the load. Twelve permits three full loading layers at the reference container dimensions. |

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `boxes_count=2` | 14 | 12 |
| 0.25 | `boxes_count=3` | 30 | 28 |
| 0.5 | `boxes_count=6` | 114 | 119 |
| 0.75 | `boxes_count=9` | 252 | 277 |
| 1 | `boxes_count=12` | 444 | 507 |
| 1.5 | `boxes_count=18` | 990 | 1,151 |
| 2 | `boxes_count=24` | 1,752 | 2,044 |
| 3 | `boxes_count=36` | 3,924 | 4,632 |
| 4 | `boxes_count=48` | 6,960 | 8,363 |
| 6 | `boxes_count=72` | 15,624 | 20,000 |
| 8 | `boxes_count=96` | 27,744 | 36,672 |
| 12 | `boxes_count=144` | 62,352 | 82,656 |
| 16 | `boxes_count=192` | 110,784 | 147,072 |
| 24 | `boxes_count=288` | 249,120 | 331,200 |
| 32 | `boxes_count=384` | 442,752 | 589,056 |

## Generate instances

```bash
python library/generate.py fhnw-binpack4-4 --seeds 1-10 --out instances/
python library/generate.py fhnw-binpack4-4 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'easy': 1, 'unsolved': 1}, crosscheck agree, structural fidelity 0.9855.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
