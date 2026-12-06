# Rectangular symbol placement for graph drawing

Choose integer coordinates $x_{i,a}$ for the lower-left corner of each rectangular symbol on a square canvas, leaving at least one grid unit between each pair horizontally or vertically. Minimize the sum of Manhattan distances between the centers of connected symbols, weighted by $w$, plus the sum of Manhattan distances from symbol centers to the canvas center, using distance allowances $d_{e,a}$ and $c_{i,a}$, respectively.

- Entry: `graphdraw-domain/e8cbd694c1a0`; class: Location and layout
- Level: Imitation. Instances copy the structure and statistics of an existing instance, or the problem has no available source. No available source defines the problem behind graphdraw-domain: the MIPLIB page names entity placement as the modeled phase and leaves edge routing to a later one, and the placement inputs, feasible positions, constraints and exact objective would come from the paper it cites, by Cézar Augusto N. e Silva and Haroldo Gambini Santos (2017). Instances copy the structure of the original, with its groups of variables and rows in the same proportions, and their objects follow that instance, since no source states the conditions they must meet.
- MIPLIB instance: [graphdraw-domain](https://miplib.zib.de/instance_details_graphdraw-domain.html)
- Defined by: [MIPLIB 2017 instance graphdraw-domain](https://miplib.zib.de/instance_details_graphdraw-domain.html). The original instance itself: no retrieved source states the problem, so its structure defines it.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `symbols` | size | 10 | 3–80 | Number of rectangular symbols in the diagram. Connections and all pair and triple relations scale with this count. |

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `symbols=3` | 30 | 53 |
| 0.5 | `symbols=5` | 74 | 160 |
| 0.75 | `symbols=8` | 170 | 488 |
| 1 | `symbols=10` | 254 | 865 |
| 1.5 | `symbols=15` | 534 | 2,595 |
| 2 | `symbols=20` | 914 | 5,850 |
| 3 | `symbols=30` | 1,974 | 18,935 |
| 4 | `symbols=40` | 3,434 | 44,120 |
| 6 | `symbols=60` | 7,554 | 146,790 |
| 8 | `symbols=80` | 13,274 | 345,860 |

## Generate instances

```bash
python library/generate.py graphdraw-domain --seeds 1-10 --out instances/
python library/generate.py graphdraw-domain --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.9999.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
