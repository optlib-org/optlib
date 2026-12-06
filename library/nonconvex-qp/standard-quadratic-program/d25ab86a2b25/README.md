# Standard quadratic programming over the simplex

Choose continuous weights $x_{i} \ge 0$ for $i \in I$ such that $\sum_{i \in I} x_{i} = 1$. Minimize a nonconvex quadratic cost in which $Q_{i,i}$ multiplies each squared weight $x_{i}^{2}$ and $2Q_{i,j}$ multiplies each pairwise product $x_{i}x_{j}$ for $i < j$.

- Entry: `standard-quadratic-program/d25ab86a2b25`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each coefficient on or above the diagonal is uniform on (0, 1], and each off-diagonal value is mirrored across the diagonal. If no off-diagonal value exceeds the average of its two diagonal values, the first two diagonal values are set to 0.25 and their shared off-diagonal value to 0.75, which ensures negative curvature.
- Reference: Bomze, Peng, Qiu, Yıldırım (2024). [Tighter yet more tractable relaxations and nontrivial instance generation for sparse standard quadratic optimization](https://arxiv.org/pdf/2406.01239).
- Defined by: Bomze et al. (2024), [Tighter yet more tractable relaxations and nontrivial instance generation for sparse standard quadratic optimization](https://arxiv.org/pdf/2406.01239). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `n` | size | 160 | 30–1600 | Number of simplex coordinates. Each added coordinate contributes one weight, one square term, and an interaction with every existing coordinate. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 160 variables, and the median solve over 3 seeds takes 17.01 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=30` | 30 | 1 |
| 0.25 | `n=40` | 40 | 1 |
| 0.5 | `n=80` | 80 | 1 |
| 0.75 | `n=120` | 120 | 1 |
| 1 | `n=160` | 160 | 1 |
| 1.5 | `n=240` | 240 | 1 |
| 2 | `n=320` | 320 | 1 |
| 3 | `n=480` | 480 | 1 |
| 4 | `n=640` | 640 | 1 |
| 6 | `n=960` | 960 | 1 |
| 8 | `n=1280` | 1,280 | 1 |
| 12 | `n=1920` | 1,920 | 1 |
| 16 | `n=2560` | 2,560 | 1 |
| 24 | `n=3840` | 3,840 | 1 |
| 32 | `n=5120` | 5,120 | 1 |

## Generate instances

```bash
python library/generate.py standard-quadratic-program --seeds 1-10 --out instances/
python library/generate.py standard-quadratic-program --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
