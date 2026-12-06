# Variable-speed pump scheduling in water distribution networks

The schedule chooses which pumps run each hour $x_{p,k}$ and their relative speeds $s_{p,k}$ to minimize electricity cost $\tau \sum_{k \in K} c_{k} \sum_{p \in M} P_{p,k}$. It must meet junction demand $d_{j,k}$, respect piecewise-linear relationships for pipe head loss and pump head gain, and keep tank levels $t_{a,k}$ within operating bounds while satisfying end-of-horizon requirements.

- Entry: `variable-speed-pump-scheduling/e44c97f66dfb`; class: Energy and utilities
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each station has the same layout of four pipes, two parallel pumps, one tank and one customer joined through a shared header. Random pipe dimensions give the resistances, a random time shift places each customer's daily demand peaks, and the chosen mean demand and tank elevation give the pump curves.
- Reference: Janus, Ulanicki, Diao (2023). [Optimal Scheduling of Variable Speed Pumps using Mixed Integer Linear Programming - Towards an Automated Approach](https://arxiv.org/pdf/2309.04715).
- Defined by: Janus et al. (2023), [Optimal Scheduling of Variable Speed Pumps using Mixed Integer Linear Programming - Towards an Automated Approach](https://arxiv.org/pdf/2309.04715). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `periods` | size | 12 | 6–192 | Number of hourly scheduling periods. |
| `pipe_segments` | data | 3 | 3–8 | Number of signed interpolation intervals per pipe. |
| `scenario` | data | 40 | 0–80 | Zero-based Cartesian-product case, diameter varying fastest. |
| `stations` | size | 1 | 1–8 | Number of pumping stations and associated service districts. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 792 variables, and the median solve over 3 seeds takes 13.04 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `periods=6`, `stations=1` | 396 | 620 |
| 0.75 | `periods=9`, `stations=1` | 594 | 929 |
| 1 | `periods=12`, `stations=1` | 792 | 1,238 |
| 1.5 | `periods=18`, `stations=2` | 2,358 | 3,694 |
| 2 | `periods=24`, `stations=2` | 3,144 | 4,924 |
| 3 | `periods=36`, `stations=3` | 7,056 | 11,058 |
| 4 | `periods=48`, `stations=4` | 12,528 | 19,640 |
| 6 | `periods=72`, `stations=6` | 28,152 | 44,148 |
| 8 | `periods=96`, `stations=8` | 50,016 | 78,448 |
| 12 | `periods=144`, `stations=12` | 112,464 | 176,424 |
| 16 | `periods=192`, `stations=16` | 199,872 | 313,568 |
| 24 | `periods=288`, `stations=24` | 449,568 | 705,360 |

## Generate instances

```bash
python library/generate.py variable-speed-pump-scheduling --seeds 1-10 --out instances/
python library/generate.py variable-speed-pump-scheduling --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
