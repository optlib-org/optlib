# Set partitioning for bus driver duty scheduling

For a fixed bus timetable, choose among feasible driver duties $j \in J$ using binary decisions $x_{j}$ to minimize total cost $\sum_{j \in J} c_{j}x_{j}$. The selected duties must cover each passenger task $r \in T$ exactly once and each garage task $r \in H$ exactly $u_{a_{r}}$ times, once if its movement is scheduled and zero times otherwise.

- Entry: `ivu52/707c3cb6993b`; class: Transportation and routing
- Level: Scenario. Instances are built from a simulated application, following its rules. The generator builds a bus timetable with random garage and route choices, departure offsets and trip durations, and turns each passenger trip and garage movement into a driving task. Every task has a single-task duty, longer duties are sampled by matching stations and times under the work and break limits, and a duty's cost follows from its type, time on duty and breaks.
- MIPLIB instance: [ivu52](https://miplib.zib.de/instance_details_ivu52.html)
- Defined by: Borndörfer et al. (2004), [A Bundle Method for Integrated Multi-Depot Vehicle and Duty Scheduling in Public Transit](https://opus4.kobv.de/opus4-zib/files/789/ZR-04-14.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `duties_per_task` | difficulty | 48 | 4–64 | Number of ordinary legal candidates sampled per anchor task when available. Increasing the quota expands driver choices. Duties sampled at several anchors appear once. |
| `vehicle_blocks` | size | 80 | 8–640 | Number of buses performing distinct scheduled blocks. Each adds 16 passenger trips, two scheduled garage movements and one alternative garage movement. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 74,480 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `vehicle_blocks=10` | 9,310 | 190 |
| 0.25 | `vehicle_blocks=20` | 18,620 | 380 |
| 0.5 | `vehicle_blocks=40` | 37,240 | 760 |
| 0.75 | `vehicle_blocks=60` | 55,860 | 1,140 |
| 1 | `vehicle_blocks=80` | 74,480 | 1,520 |
| 1.5 | `vehicle_blocks=120` | 111,720 | 2,280 |
| 2 | `vehicle_blocks=160` | 148,960 | 3,040 |
| 3 | `vehicle_blocks=240` | 223,440 | 4,560 |
| 4 | `vehicle_blocks=320` | 297,919 | 6,080 |
| 6 | `vehicle_blocks=480` | 446,880 | 9,120 |

## Generate instances

```bash
python library/generate.py ivu52 --seeds 1-10 --out instances/
python library/generate.py ivu52 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity 0.8188.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
