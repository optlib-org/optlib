# Academic course timetabling with student subgroup enrollment

Meeting assignments $x_{s,d,t,r}$ place sections in eligible rooms $E_s$, and enrollments $e_{g,s}$ assign each subgroup to one section per required course in $C_g$. The timetable minimizes weighted penalties for undesirable teaching times, teaching-day patterns and clustered non-lab meetings $q_{s,d}$. It must honor weekly periods $h_s$, fixed meetings $F_s$, section capacities $k_s$ and lecture–lab links, keep labs in uninterrupted blocks, and prevent room, main instructor and subgroup conflicts.

- Entry: `academictimetablesmall/747c4a4ab494`; class: Scheduling and timetabling
- Level: Scenario. Instances are built from a simulated application, following its rules. Each track has a fixed course catalog and two student groups, one of 15 students and one of random size from 2 to 7. Course requirements decide which sections each group can attend, room type and seat count decide which requested rooms a section can use, and instructor time preferences and required meeting times are random.
- MIPLIB instance: [academictimetablesmall](https://miplib.zib.de/instance_details_academictimetablesmall.html)
- Defined by: Friedman (2017), [Automated timetabling for small colleges and high schools using huge integer programs](https://optimization-online.org/wp-content/uploads/2016/12/5787.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `requested_days` | difficulty | 1 | 1–3 | Distinct days per professor carrying time requests. Larger values restrict preferred teaching times. |
| `tracks` | size | 6 | 1–48 | Number of on-campus curriculum cohorts, scaling students, courses, faculty and rooms together. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 11,894 variables, and the median solve over 3 seeds takes 12.4 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `tracks=1` | 1,511 | 2,764 |
| 0.25 | `tracks=2` | 3,966 | 6,100 |
| 0.5 | `tracks=3` | 5,877 | 8,930 |
| 0.75 | `tracks=4` | 7,932 | 12,198 |
| 1 | `tracks=6` | 11,894 | 18,256 |
| 1.5 | `tracks=9` | 17,773 | 27,221 |
| 2 | `tracks=12` | 23,790 | 36,508 |
| 3 | `tracks=18` | 35,684 | 54,794 |
| 4 | `tracks=24` | 47,575 | 73,096 |
| 6 | `tracks=36` | 71,369 | 109,630 |
| 8 | `tracks=48` | 95,158 | 146,164 |
| 12 | `tracks=72` | 142,745 | 219,204 |
| 16 | `tracks=96` | 190,318 | 292,351 |
| 24 | `tracks=144` | 285,465 | 438,274 |
| 32 | `tracks=192` | 380,639 | 584,702 |

## Generate instances

```bash
python library/generate.py academictimetablesmall --seeds 1-10 --out instances/
python library/generate.py academictimetablesmall --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity 0.8891.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
