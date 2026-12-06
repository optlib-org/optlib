# Curriculum-based course timetabling

For each course $c \in C$, the assignment $x_{c,d,s,r}$ schedules $L_c$ weekly lectures in distinct available periods $(d,s) \in A_c$, each in one room $r \in R$. Simultaneous lectures cannot share a room, teacher $\tau_c$ or curriculum $u \in U$. The timetable minimizes weighted penalties for seat shortages $\delta_{c,r}$ per lecture, teaching-day shortfalls $m_{c,k}$, isolated curriculum lectures $z_{u,d,s}$ and extra rooms per course $\sum_{r \in R} v_{c,r}-1$.

- Entry: `comp07-2idx/3d8f21f9a649`; class: Scheduling and timetabling
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each cohort of six courses adds one room to a shared pool and has 18 weekly lectures, with course loads and teacher assignments random within those limits. Room capacities and course enrollments are drawn directly, courses are grouped into curricula, and a random planted timetable keeps track courses from overlapping and the scheduled lectures available.
- MIPLIB instance: [comp07-2idx](https://miplib.zib.de/instance_details_comp07-2idx.html)
- Defined by: Gaspero et al. (2007), [The Second International Timetabling Competition (ITC-2007): Curriculum-based Course Timetabling (Track 3)](https://web.archive.org/web/20260220183440/https://www.eeecs.qub.ac.uk/itc2007/curriculmcourse/report/curriculumtechreport.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `blocked_fraction` | difficulty | 0.4 | 0.05–0.4 | Fraction of each course's non-witness periods made unavailable. Larger values tighten scheduling flexibility. |
| `cohorts` | size | 2 | 1–32 | Number of academic cohorts, each contributing six courses and one room to the shared campus pool. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 880 variables, and the median solve over 3 seeds takes 28.53 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `cohorts=1` | 341 | 875 |
| 0.75 | `cohorts=2` | 891 | 1,931 |
| 1.5 | `cohorts=3` | 1,640 | 3,139 |
| 2 | `cohorts=4` | 2,625 | 4,654 |
| 3 | `cohorts=6` | 5,223 | 8,205 |
| 4 | `cohorts=8` | 8,696 | 12,694 |
| 6 | `cohorts=12` | 18,240 | 24,271 |
| 8 | `cohorts=16` | 31,182 | 39,069 |
| 12 | `cohorts=24` | 67,522 | 79,567 |
| 16 | `cohorts=32` | 117,552 | 133,383 |
| 24 | `cohorts=48` | 258,609 | 282,962 |
| 32 | `cohorts=64` | 455,162 | 487,545 |

## Generate instances

```bash
python library/generate.py comp07-2idx --seeds 1-10 --out instances/
python library/generate.py comp07-2idx --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 1, 'unsolved': 1}, crosscheck agree, structural fidelity 0.846.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
