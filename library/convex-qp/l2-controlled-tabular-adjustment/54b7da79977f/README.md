# Least squares controlled tabular adjustment

Choose a signed change $z_{i}$ for each table cell $i \in I$ to minimize the weighted sum of squared changes $\sum_{i \in I} w_{i} z_{i}^{2}$. The changes must preserve every marginal total and keep each released value within its bounds, $L_{i} \le a_{i}+z_{i} \le U_{i}$. Each protected cell $i \in S$ must increase by at least $p_{i}$.

- Entry: `l2-controlled-tabular-adjustment/54b7da79977f`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. A fixed grid of regions, 17 industries and two periods is filled with random values, and each randomly chosen sensitive cell is then set to ten times its planted upward adjustment. The grid decides which cells add up to each total, and the final cell values give the totals, release bounds and protection levels.
- Reference: Castro (2005). [Quadratic interior-point methods in statistical disclosure control](https://www-eio.upc.edu/~jcastro/publications/papers/cms2005.pdf).
- Defined by: Castro (2005), [Quadratic interior-point methods in statistical disclosure control](https://www-eio.upc.edu/~jcastro/publications/papers/cms2005.pdf). A publication by the authors of the publication MIPLIB cites, on the same application.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `protected_fraction` | difficulty | 0.12 | 0.02–0.5 | Count multiplier. Select ceil(protected_fraction * floor(R/2) * floor(C/2)) distinct cells uniformly from all internal cells. |
| `regions` | size | 10880 | 2–10880 | Number of regional categories in the table. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 369,920 variables, and the median solve over 3 seeds takes 2.38 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `regions=1360` | 46,240 | 25,874 |
| 0.25 | `regions=2720` | 92,480 | 51,714 |
| 0.5 | `regions=5440` | 184,960 | 103,394 |
| 0.75 | `regions=8160` | 277,440 | 155,074 |
| 1 | `regions=10880` | 369,920 | 206,754 |
| 1.5 | `regions=16320` | 554,880 | 310,114 |

## Generate instances

```bash
python library/generate.py l2-controlled-tabular-adjustment --seeds 1-10 --out instances/
python library/generate.py l2-controlled-tabular-adjustment --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
