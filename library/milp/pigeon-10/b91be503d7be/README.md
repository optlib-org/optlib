# Three-dimensional container loading with unit cubes

Choose which unit cubes to load ($p_{i}$), their allowed orientations ($o_{i,r}$), and their lower-corner coordinates ($x_{i,h}$) to maximize total loaded value $\sum_{i \in I} w_{i} p_{i}$. Each loaded cube must fit within the container dimensions $D_{h}$. Loaded cubes may touch, but their interiors cannot overlap.

- Entry: `pigeon-10/b91be503d7be`; class: Packing, cutting and knapsack
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. For a positive integer n, there are n + 1 unit cubes and a container of 1.1 by 1.1 by n. Each cube is worth 1, its volume, and may take any of the six axis permutations. Nothing is random.
- MIPLIB instance: [pigeon-10](https://miplib.zib.de/instance_details_pigeon-10.html)
- Defined by: Allen et al. (2021), [A Space-Indexed Formulation of Packing Boxes into a Larger Box](https://arxiv.org/pdf/2101.00441). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `n` | size | 12 | 1–80 | Longitudinal container length in unit-cube sides. The available supply is n+1 individual cubes. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 598 variables, and the median solve over 3 seeds takes 12.14 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=2` | 48 | 49 |
| 0.25 | `n=3` | 76 | 83 |
| 0.5 | `n=6` | 196 | 239 |
| 0.75 | `n=9` | 370 | 476 |
| 1 | `n=12` | 598 | 794 |
| 1.5 | `n=18` | 1,216 | 1,673 |
| 2 | `n=24` | 2,050 | 2,876 |
| 3 | `n=36` | 4,366 | 6,254 |
| 4 | `n=48` | 7,546 | 10,928 |
| 6 | `n=72` | 16,498 | 24,164 |
| 8 | `n=96` | 28,906 | 42,584 |
| 12 | `n=144` | 64,090 | 94,976 |
| 16 | `n=192` | 113,098 | 168,104 |
| 24 | `n=288` | 252,586 | 376,568 |
| 32 | `n=384` | 447,370 | 667,976 |

## Generate instances

```bash
python library/generate.py pigeon-10 --seeds 1-10 --out instances/
python library/generate.py pigeon-10 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity 0.8951.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
