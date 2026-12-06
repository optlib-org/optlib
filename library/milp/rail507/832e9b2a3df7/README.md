# Railway crew scheduling by set covering

From the set $J$ of feasible crew duties, choose which duties to select ($x_{j}=1$) to minimize total cost $\sum_{j\in J} c_{j}x_{j}$. Every train task $k\in K$ must appear in the task set $T_{j}$ of at least one selected duty, and duties may overlap.

- Entry: `rail507/832e9b2a3df7`; class: Transportation and routing
- Level: Scenario. Instances are built from a simulated application, following its rules. Random station locations fix the track layout, and train services with random departure times give the tasks crews must cover. Timetables, rolling-stock assignments and meal rules decide which tasks can form a duty that returns to its base, and, up to a fixed quota, duties of at least four tasks with the least idle time per task get the lower cost.
- MIPLIB instance: [rail507](https://miplib.zib.de/instance_details_rail507.html)
- Defined by: Rossum (2026), [Branch and Price for Railway Crew Scheduling: Benchmark Instances and Computational Study](https://arxiv.org/pdf/2606.10081). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `corridors` | size | 2 | 1–32 | Number of operated interstation corridors. Each adds a large station to the initial station and 128 scheduled tasks. |
| `duties_per_task` | difficulty | 5 | 2–60 | Distinct four-task alternatives sampled per anchor task before global deduplication. Also sets the number of wider-network path draws per anchor. Increasing it expands scheduling choice. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 2,397 variables, and the median solve over 3 seeds takes 57.81 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `corridors=1` | 1,201 | 121 |
| 0.75 | `corridors=2` | 2,398 | 241 |
| 1.5 | `corridors=3` | 3,244 | 336 |
| 2 | `corridors=4` | 4,348 | 453 |
| 3 | `corridors=6` | 5,846 | 622 |
| 4 | `corridors=8` | 7,439 | 807 |
| 6 | `corridors=12` | 9,884 | 1,061 |
| 8 | `corridors=16` | 10,506 | 1,131 |
| 12 | `corridors=24` | 15,542 | 1,695 |
| 16 | `corridors=32` | 19,047 | 2,081 |
| 24 | `corridors=48` | 13,584 | 1,469 |
| 32 | `corridors=64` | 18,308 | 1,970 |
| 48 | `corridors=96` | 14,331 | 1,547 |
| 64 | `corridors=128` | 14,957 | 1,617 |
| 96 | `corridors=192` | 24,812 | 2,675 |
| 128 | `corridors=256` | 27,917 | 2,989 |

## Generate instances

```bash
python library/generate.py rail507 --seeds 1-10 --out instances/
python library/generate.py rail507 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.901.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
