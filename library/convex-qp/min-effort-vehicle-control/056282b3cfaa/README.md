# Minimum effort vehicle control to reach the origin at rest

Choose position $p_{i,k}$, velocity $v_{i,k}$ and acceleration $a_{i,k}$ on each axis $i \in I$ at each time node $k \in K$ to minimize the trapezoidal approximation of the integral of squared acceleration. The vehicle starts at $p_{i,0}=b_i$ with $v_{i,0}=c_i$ and must reach $p_{i,N}=v_{i,N}=0$ at the fixed arrival time. Trapezoidal dynamics link consecutive nodes, and $\ell \le a_{i,k} \le u$ throughout.

- Entry: `min-effort-vehicle-control/056282b3cfaa`; class: Optimal control and PDE-constrained optimization
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Every instance has the same starting position and velocity, acceleration limits and time horizon. The number of grid points sets the spacing between consecutive points and how many times the trapezoidal update equations apply. Nothing is random.
- Reference: Toint (1993). [UBH1](https://bitbucket.org/optrove/sif/raw/master/UBH1.SIF).
- Defined by: Toint (1993), [UBH1](https://bitbucket.org/optrove/sif/raw/master/UBH1.SIF). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_grid_points` | size | 5001 | 3–40008 | Number of nodes at which the vehicle state and control are represented over the fixed physical horizon. The collection benchmark uses 2001 nodes. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 45,009 variables, and the median solve over 3 seeds takes 3.91 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_grid_points=625` | 5,625 | 3,744 |
| 0.25 | `num_grid_points=1250` | 11,250 | 7,494 |
| 0.5 | `num_grid_points=2500` | 22,500 | 14,994 |
| 0.75 | `num_grid_points=3751` | 33,759 | 22,500 |
| 1 | `num_grid_points=5001` | 45,009 | 30,000 |
| 1.5 | `num_grid_points=7502` | 67,518 | 45,006 |
| 2 | `num_grid_points=10002` | 90,018 | 60,006 |
| 3 | `num_grid_points=15003` | 135,027 | 90,012 |
| 4 | `num_grid_points=20004` | 180,036 | 120,018 |
| 6 | `num_grid_points=30006` | 270,054 | 180,030 |
| 8 | `num_grid_points=40008` | 360,072 | 240,042 |
| 12 | `num_grid_points=60012` | 540,108 | 360,066 |

## Generate instances

```bash
python library/generate.py min-effort-vehicle-control --seeds 1-10 --out instances/
python library/generate.py min-effort-vehicle-control --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
