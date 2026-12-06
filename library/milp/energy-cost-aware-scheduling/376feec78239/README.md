# Cloud task scheduling with electricity and server switching costs

Assign each task to one server and a start time in $W_{j}$ using $x_{j,m,s}$, and choose when each server runs using $v_{m,t}$. Tasks run without interruption, and their combined resource demands $u_{j,r}$ on each server must stay within its capacities $c_{m,r}$ in every period. Minimize electricity costs for task power $p_{j}$ and server idle power $b_{m}$ at forecast prices $f_{t}$, plus startup charges $a_{m}y_{m,t}$ and shutdown charges $k_{m}z_{m,t}$.

- Entry: `energy-cost-aware-scheduling/376feec78239`; class: Scheduling and timetabling
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each task has a random duration and resource needs, a time window around a sampled start, and a power draw based on its CPU need plus a random amount. Server idle power and switching costs are random, capacities are raised where needed to fit the sampled schedule, and electricity prices follow a morning-and-evening peak curve with correlated forecast errors.
- Reference: Simonis, O’Sullivan, Mehta, Hurley, Cauwer (2014). [Energy-Cost Aware Scheduling/Forecasting Competition](https://www.csplib.org/Problems/prob059/assets/iconchallenge.pdf).
- Defined by: Simonis et al. (2014), [Energy-Cost Aware Scheduling/Forecasting Competition](https://www.csplib.org/Problems/prob059/assets/iconchallenge.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_servers` | size | 3 | 1–40 | Number of available physical servers. |
| `num_tasks` | size | 60 | 5–2048 | Number of customer tasks in the day. |
| `resolution_index` | data | 11 | 0–11 | Zero-based index into the minute resolutions (5,6,8,9,10,12,15,16,18,20,24,30). Each divides 1440. |
| `window_slack` | difficulty | 3 | 1–6 | Maximum additional periods in a task window beyond its duration. Larger values permit more competing placements. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 894 variables, and the median solve over 3 seeds takes 28.62 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_servers=1`, `num_tasks=8` | 165 | 390 |
| 0.25 | `num_servers=1`, `num_tasks=15` | 177 | 408 |
| 0.5 | `num_servers=2`, `num_tasks=30` | 426 | 858 |
| 0.75 | `num_servers=2`, `num_tasks=45` | 500 | 885 |
| 1 | `num_servers=3`, `num_tasks=60` | 879 | 1,320 |
| 1.5 | `num_servers=4`, `num_tasks=90` | 1,460 | 1,800 |
| 2 | `num_servers=6`, `num_tasks=120` | 2,673 | 2,667 |
| 3 | `num_servers=9`, `num_tasks=180` | 5,242 | 4,068 |
| 4 | `num_servers=12`, `num_tasks=240` | 9,000 | 5,388 |
| 6 | `num_servers=18`, `num_tasks=360` | 18,513 | 8,136 |
| 8 | `num_servers=24`, `num_tasks=480` | 32,376 | 10,848 |
| 12 | `num_servers=36`, `num_tasks=720` | 69,876 | 16,272 |
| 16 | `num_servers=48`, `num_tasks=960` | 121,248 | 21,696 |
| 24 | `num_servers=72`, `num_tasks=1440` | 266,184 | 32,544 |
| 32 | `num_servers=96`, `num_tasks=1920` | 469,632 | 43,392 |

## Generate instances

```bash
python library/generate.py energy-cost-aware-scheduling --seeds 1-10 --out instances/
python library/generate.py energy-cost-aware-scheduling --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
