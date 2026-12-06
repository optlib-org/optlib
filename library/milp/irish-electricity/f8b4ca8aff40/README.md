# Unit commitment for an Irish power system

Choose the hourly on/off status $u_{g,t}$, startup $v_{g,t}$, shutdown $w_{g,t}$ and power output $p_{g,t}$ of each thermal unit to minimize no-load, startup and piecewise-linear fuel costs while meeting demand $D_t$ and spinning reserve $R_t$. Generation bounds, ramp limits and minimum up and down times restrict the schedule.

- Entry: `irish-electricity/f8b4ca8aff40`; class: Energy and utilities
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each unit's minimum and maximum output and its cost segment lengths are drawn from distributions fitted to the original instance, and its ramp, startup and shutdown limits equal its minimum output. Demand and reserve requirements are computed from a planted commitment schedule, and the model is a standard unit commitment formulation.
- MIPLIB instance: [irish-electricity](https://miplib.zib.de/instance_details_irish-electricity.html)

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_periods` | size | 48 | 24–168 | Number of hourly time periods. |
| `num_segments` | size | 5 | 1–5 | Number of piecewise-linear segments per unit. |
| `num_units` | size | 16 | 8–96 | Number of thermal generation units. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 6,912 variables, and the median solve over 3 seeds takes 60.13 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_periods=24`, `num_segments=1`, `num_units=8` | 960 | 1,968 |
| 0.5 | `num_periods=24`, `num_segments=2`, `num_units=8` | 1,152 | 2,160 |
| 0.75 | `num_periods=36`, `num_segments=4`, `num_units=12` | 3,456 | 5,688 |
| 1 | `num_periods=48`, `num_segments=5`, `num_units=16` | 6,912 | 10,848 |
| 1.5 | `num_periods=72`, `num_segments=8`, `num_units=24` | 20,736 | 29,520 |
| 2 | `num_periods=96`, `num_segments=10`, `num_units=32` | 43,008 | 58,560 |
| 3 | `num_periods=144`, `num_segments=15`, `num_units=48` | 131,328 | 166,176 |
| 4 | `num_periods=192`, `num_segments=20`, `num_units=64` | 294,912 | 356,736 |
| 6 | `num_periods=288`, `num_segments=30`, `num_units=96` | 940,032 | 1,078,848 |

## Generate instances

```bash
python library/generate.py irish-electricity --seeds 1-10 --out instances/
python library/generate.py irish-electricity --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by Gurobi 11.0.1.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.7882.

## Provenance

- Written with the OPTLIB workflow 0.1.0.
- Added 2026-11-18.
