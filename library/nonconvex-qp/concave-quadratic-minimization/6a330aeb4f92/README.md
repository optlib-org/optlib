# Linearly constrained separable concave quadratic minimization

Choose nonnegative continuous values for $x_{j}$ and $y_{h}$ to minimize the sum of concave quadratic costs $-\tfrac{1}{2}q_{j}(x_{j}-d_{j})^{2}$ and linear costs $c_{h}y_{h}$. Individual bounds $x_{j}\le\bar{x}_{j}$ and $y_{h}\le\bar{y}_{h}$ cap each coordinate, and shared linear inequalities couple the two groups.

- Entry: `concave-quadratic-minimization/6a330aeb4f92`; class: Mathematical problem classes
- Level: Imitation. Instances copy the structure and statistics of an existing instance, or the problem has no available source. The cited paper by Phillips and Rosen (1988) is known only by its abstract, so the problem statement supplies the constraints and the objective. Around a planted point with coordinates uniform on [1, 2], each coordinate is capped at twice its value, and shared inequalities with random signed coefficients have right-hand sides at the point's activity plus a given fraction of their range over the box. Curvatures are uniform on [1, 2], each center is uniform between 40% and 60% of its cap, and linear costs are uniform on [−0.5, 0.5].
- Reference: Phillips, Rosen (1988). [A parallel algorithm for constrained concave quadratic global minimization](https://portal.mardi4nfdi.de/wiki/Item:Q1116888).
- Defined by: Phillips and Rosen (1988), [A parallel algorithm for constrained concave quadratic global minimization](https://portal.mardi4nfdi.de/wiki/Item:Q1116888). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `k` | size | 31 | 2–1600 | Number of coordinates with linear objective costs. |
| `n` | size | 59 | 2–400 | Number of coordinates with strictly negative quadratic curvature. |
| `slack_fraction` | difficulty | 0.04 | 0.0–0.2 | Margin above the witness activity in each shared inequality, as a fraction of the row's full activity range over the coordinate box. Increasing it loosens every shared inequality for fixed draws. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 90 variables, and the median solve over 3 seeds takes 30.57 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `k=4`, `n=7` | 11 | 25 |
| 0.25 | `k=8`, `n=15` | 23 | 53 |
| 0.5 | `k=16`, `n=30` | 46 | 106 |
| 0.75 | `k=23`, `n=44` | 67 | 155 |
| 1 | `k=31`, `n=59` | 90 | 208 |
| 1.5 | `k=46`, `n=88` | 134 | 310 |
| 2 | `k=62`, `n=118` | 180 | 416 |
| 3 | `k=93`, `n=177` | 270 | 624 |
| 4 | `k=124`, `n=236` | 360 | 832 |
| 6 | `k=186`, `n=354` | 540 | 1,248 |
| 8 | `k=248`, `n=472` | 720 | 1,664 |
| 12 | `k=372`, `n=708` | 1,080 | 2,496 |
| 16 | `k=496`, `n=944` | 1,440 | 3,328 |
| 24 | `k=744`, `n=1416` | 2,160 | 4,992 |
| 32 | `k=992`, `n=1888` | 2,880 | 6,656 |
| 48 | `k=1488`, `n=2832` | 4,320 | 9,984 |
| 64 | `k=1984`, `n=3776` | 5,760 | 13,312 |
| 96 | `k=2976`, `n=5664` | 8,640 | 19,968 |
| 128 | `k=3968`, `n=7552` | 11,520 | 26,624 |
| 192 | `k=5952`, `n=11328` | 17,280 | 39,936 |
| 256 | `k=7936`, `n=15104` | 23,040 | 53,248 |

## Generate instances

```bash
python library/generate.py concave-quadratic-minimization --seeds 1-10 --out instances/
python library/generate.py concave-quadratic-minimization --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 1, 'easy': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-02.
