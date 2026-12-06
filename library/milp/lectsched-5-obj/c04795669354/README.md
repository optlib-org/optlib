# University lecture scheduling with minimum course overlaps

Assign each lecture $\ell\in L$ to one period $t\in T$ and one room $r\in R$. Each course $c\in C$ and each room can have at most one lecture per period. Minimize $\sum_{(c,d)\in E}\sum_{t\in T}z_{c,d,t}$, counting one overlap per period when both courses in a pair $(c,d)\in E$ meet and share a student.

- Entry: `lectsched-5-obj/c04795669354`; class: Scheduling and timetabling
- Level: Scenario. Instances are built from a simulated application, following its rules. Each program spreads 22 weekly lectures over seven courses by shuffling their lecture counts, and filling rooms in blocks of 20 periods sets the number of rooms. Each student takes four core courses and one random elective, and each pair of courses that share a student counts once in every period in which both meet.
- MIPLIB instance: [lectsched-5-obj](https://miplib.zib.de/instance_details_lectsched-5-obj.html)
- Defined by: Schaerf (1995), [A survey of automated timetabling](https://ir.cwi.nl/pub/4935/4935D.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `program_count` | size | 4 | 1–32 | Number of degree programs sharing the campus. Each adds seven courses, 22 weekly lectures and 42 students. Room supply scales with the lecture load. |
| `visiting_students` | difficulty | 3 | 1–5 | Students per six-person advising group taking their elective in the neighboring program when available. Increasing this count exposes more cross-program course pairs to overlap penalties. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 7,920 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `program_count=1` | 1,280 | 1,602 |
| 0.5 | `program_count=2` | 3,320 | 4,624 |
| 0.75 | `program_count=3` | 5,520 | 7,286 |
| 1 | `program_count=4` | 7,920 | 9,708 |
| 1.5 | `program_count=6` | 13,560 | 14,552 |
| 2 | `program_count=8` | 20,320 | 19,396 |
| 3 | `program_count=12` | 38,880 | 29,104 |
| 4 | `program_count=16` | 60,800 | 38,792 |
| 6 | `program_count=24` | 121,440 | 58,188 |
| 8 | `program_count=32` | 202,240 | 77,584 |
| 12 | `program_count=48` | 417,600 | 116,356 |

## Generate instances

```bash
python library/generate.py lectsched-5-obj --seeds 1-10 --out instances/
python library/generate.py lectsched-5-obj --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity 0.7338.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
