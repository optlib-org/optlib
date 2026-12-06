# Satellite observation scheduling

Choose at most one resource $j \in J$ and compatible visibility window $k \in K_{i,j}$ for each mission $i \in I$ using $x_{i,j,k}$, and set its start time $t_i$ to fit the observation within that window. Maximize the total reward from completed missions, each worth $w_i$, while respecting each resource’s imaging-time budget $A_j$ and allowing a gap of at least $g_j$ between successive observations on that resource.

- Entry: `satellites2-40/d33bc76eb463`; class: Scheduling and timetabling
- Level: Scenario. Instances are built from a simulated application, following its rules. Targets are scattered around seven geographic centers, with two visible-imaging requests near a planned satellite crossing. Observation durations, rewards and instrument pointing limits are random; the tracks of three satellites decide when compatible instruments can see each target, and the durations of missions that fit those windows set each instrument's time budget.
- MIPLIB instance: [satellites2-40](https://miplib.zib.de/instance_details_satellites2-40.html)
- Defined by: Chen et al. (2018), [A Mixed Integer Linear Programming Model for Multi-Satellite Scheduling](https://arxiv.org/pdf/1811.12114). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `mission_count` | size | 56 | 4–1280 | Number of distinct point-target requests in the scheduling period. |
| `usage_fraction` | difficulty | 0.36 | 0.05–1.0 | Fraction of individually eligible mission demand budgeted on each instrument, with room for one observation. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,301 variables, and the median solve over 3 seeds takes 22.59 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `mission_count=7` | 52 | 47 |
| 0.25 | `mission_count=14` | 142 | 145 |
| 0.5 | `mission_count=28` | 453 | 599 |
| 0.75 | `mission_count=42` | 933 | 1,353 |
| 1 | `mission_count=56` | 1,410 | 2,192 |
| 1.5 | `mission_count=84` | 2,810 | 4,674 |
| 2 | `mission_count=112` | 4,408 | 7,525 |
| 3 | `mission_count=168` | 9,996 | 17,857 |
| 4 | `mission_count=224` | 16,958 | 30,969 |
| 6 | `mission_count=336` | 36,791 | 69,385 |
| 8 | `mission_count=448` | 61,459 | 117,661 |
| 12 | `mission_count=672` | 146,730 | 285,071 |
| 16 | `mission_count=896` | 233,431 | 455,449 |
| 24 | `mission_count=1344` | 612,925 | 1,210,124 |

## Generate instances

```bash
python library/generate.py satellites2-40 --seeds 1-10 --out instances/
python library/generate.py satellites2-40 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.6545.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
