# Hydrothermal unit commitment with quadratic fuel costs

Choose thermal commitments $u_{i,t}$, output above the online minimum $x_{i,t}$, turbine discharge $q_{h,t}$ and spill $s_{h,t}$ to meet hourly demand $d_t$ exactly. The schedule minimizes the sum of convex quadratic fuel costs and outage-dependent startup costs. Thermal units face output and ramp limits and minimum up and down times $U_i$ and $D_i$, while water balances and storage bounds link reservoir operations along each cascade.

- Entry: `unit-commitment-quadratic-cost/351721cc86ae`; class: Energy and utilities
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Thermal units get random characteristics within size classes, which give their operating limits and fuel costs. Reservoirs are linked in cascades of up to three, with inflows and power conversion computed from random runoff and head, and hourly demand equals the combined output of a constructed thermal and hydro schedule.
- Reference: Frangioni, Furini, Gentile (2015). [Approximated perspective relaxations: a project and lift approach](https://doi.org/10.1007/s10589-015-9787-8). Computational Optimization and Applications 63, 705–735.
- Defined by: [Deterministic Unit Commitment](https://commalab.di.unipi.it/datasets/UC/). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_hydro_plants` | size | 3 | 1–160 | Reservoir and turbine pairs in the river system. |
| `num_thermal_units` | size | 20 | 3–400 | Thermal generators sharing electrical demand. |
| `ramp_factor` | difficulty | 0.5 | 0.5–1.5 | Multiplier on continuously online ramp capability. Smaller values tighten interperiod dispatch. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 2,136 variables, and the median solve over 3 seeds takes 15.28 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_hydro_plants=1`, `num_thermal_units=3` | 360 | 577 |
| 0.25 | `num_hydro_plants=1`, `num_thermal_units=5` | 552 | 947 |
| 0.5 | `num_hydro_plants=2`, `num_thermal_units=10` | 1,104 | 1,810 |
| 0.75 | `num_hydro_plants=2`, `num_thermal_units=15` | 1,584 | 2,726 |
| 1 | `num_hydro_plants=3`, `num_thermal_units=20` | 2,136 | 3,705 |
| 1.5 | `num_hydro_plants=4`, `num_thermal_units=30` | 3,168 | 5,505 |
| 2 | `num_hydro_plants=6`, `num_thermal_units=40` | 4,272 | 7,313 |
| 3 | `num_hydro_plants=9`, `num_thermal_units=60` | 6,408 | 10,952 |
| 4 | `num_hydro_plants=12`, `num_thermal_units=80` | 8,544 | 14,590 |
| 6 | `num_hydro_plants=18`, `num_thermal_units=120` | 12,816 | 21,915 |
| 8 | `num_hydro_plants=24`, `num_thermal_units=160` | 17,088 | 29,179 |
| 12 | `num_hydro_plants=36`, `num_thermal_units=240` | 25,632 | 43,846 |
| 16 | `num_hydro_plants=48`, `num_thermal_units=320` | 34,176 | 58,315 |
| 24 | `num_hydro_plants=72`, `num_thermal_units=480` | 51,264 | 87,598 |
| 32 | `num_hydro_plants=96`, `num_thermal_units=640` | 68,352 | 116,592 |
| 48 | `num_hydro_plants=144`, `num_thermal_units=960` | 102,528 | 175,527 |
| 64 | `num_hydro_plants=192`, `num_thermal_units=1280` | 136,704 | 233,764 |
| 96 | `num_hydro_plants=288`, `num_thermal_units=1920` | 205,056 | 349,884 |
| 128 | `num_hydro_plants=384`, `num_thermal_units=2560` | 273,408 | 467,136 |
| 192 | `num_hydro_plants=576`, `num_thermal_units=3840` | 410,112 | 701,101 |

## Generate instances

```bash
python library/generate.py unit-commitment-quadratic-cost --seeds 1-10 --out instances/
python library/generate.py unit-commitment-quadratic-cost --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
