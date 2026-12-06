# Uncapacitated examination timetabling with proximity costs

Choose binary assignments $x_{e,t}$ to place each exam in exactly one of $T$ timeslots, with unrestricted room capacity. Each pair $(i,j) \in C$ shares at least one student and must occupy different slots. Minimize the total proximity penalty divided by the student count $S$, charging each of the $n_{i,j}$ shared students a penalty $w_d$ that decreases from 16 for adjacent slots to 1 for slots five apart and zero beyond.

- Entry: `exam-timetabling-proximity/c9b9b627e6a2`; class: Scheduling and timetabling
- Level: Scenario. Instances are built from a simulated application, following its rules. Programs have shared foundation exams and their own exams, and student enrollments are sampled and adjusted to reach a chosen conflict density. Two exams conflict when a student takes both, and the number of students taking both multiplies the fixed penalty for scheduling them close together.
- Reference: Carter, Laporte, Lee (1996). [Examination Timetabling: Algorithmic Strategies and Applications](https://doi.org/10.1057/jors.1996.37). Journal of the Operational Research Society 47, 373–383.
- Defined by: [Benchmark Data Sets in Exam Timetabling](https://www.cs.nott.ac.uk/~pszrq/data.htm). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `density_level` | difficulty | 2 | 0–9 | Levels 0 through 8 target 6% through 46% in five-percentage-point steps. Level 9 selects the stated 47% endpoint. |
| `num_programs` | size | 3 | 1–26 | Number of academic programs. Each contributes ten specialist exams alongside forty campus foundation exams. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 700 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_programs=1` | 450 | 1,850 |
| 0.5 | `num_programs=2` | 540 | 2,652 |
| 1 | `num_programs=3` | 700 | 3,990 |
| 1.5 | `num_programs=4` | 800 | 5,200 |
| 2 | `num_programs=6` | 1,200 | 9,700 |
| 3 | `num_programs=9` | 1,690 | 17,706 |
| 4 | `num_programs=12` | 2,240 | 28,832 |
| 6 | `num_programs=18` | 3,520 | 62,172 |
| 8 | `num_programs=24` | 5,040 | 113,176 |
| 12 | `num_programs=36` | 8,800 | 282,000 |
| 16 | `num_programs=48` | 12,480 | 519,688 |
| 24 | `num_programs=72` | 22,040 | 1,340,792 |

## Generate instances

```bash
python library/generate.py exam-timetabling-proximity --seeds 1-10 --out instances/
python library/generate.py exam-timetabling-proximity --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
