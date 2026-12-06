# Student interview assignment and scheduling

Choose assignments $x_{i,j,t}$ so each student interviews with $k_{i}$ distinct companies in separate sessions from $A_{i}$, and rent enough suites $z_{r}$ for the busiest session. Minimize total assigned preference scores $p_{i,j}$ plus weekly suite rental at $w$ per suite and company attendance at $c_{j}$ per day from $y_{j,0}$ through $y_{j,1}$. Student totals stay within one point of their best $B_{i}$, and companies meet weekly bounds $[L_{j},U_{j}]$ and concurrency limits $q_{j}$.

- Entry: `conference-interview-assignment-scheduling/ac3e50f5e5ca`; class: Scheduling and timetabling
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The generator plants random interviews between students and the 15 companies, then fills in each student's ratings and five available sessions around the interviews it keeps. Weekly company bounds scale with enrollment and include the original interview counts; with more than 50 students, the kept interviews also set the suite limit and can raise a company's parallel limit above two.
- Reference: Simonis (2016). [062: Interview Assignment Problem](https://www.csplib.org/Problems/prob062/).
- Defined by: Simonis (2016), [062: Interview Assignment Problem](https://www.csplib.org/Problems/prob062/). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_students` | size | 15 | 5–400 | Number of participating students. Larger conferences use the Day 4 capacity convention. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,317 variables, and the median solve over 3 seeds takes 22.94 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_students=5` | 567 | 678 |
| 0.5 | `num_students=8` | 792 | 775 |
| 0.75 | `num_students=11` | 1,017 | 905 |
| 1 | `num_students=15` | 1,317 | 1,017 |
| 1.5 | `num_students=22` | 1,842 | 1,195 |
| 2 | `num_students=30` | 2,442 | 1,363 |
| 3 | `num_students=45` | 3,567 | 1,701 |
| 4 | `num_students=60` | 4,846 | 2,031 |
| 6 | `num_students=90` | 7,183 | 2,691 |
| 8 | `num_students=120` | 9,516 | 3,351 |
| 12 | `num_students=180` | 14,189 | 4,671 |
| 16 | `num_students=240` | 18,850 | 5,991 |
| 24 | `num_students=360` | 28,195 | 8,631 |
| 32 | `num_students=480` | 37,501 | 11,271 |
| 48 | `num_students=720` | 56,189 | 16,551 |
| 64 | `num_students=960` | 74,868 | 21,831 |
| 96 | `num_students=1440` | 112,195 | 32,391 |
| 128 | `num_students=1920` | 149,529 | 42,951 |
| 192 | `num_students=2880` | 224,245 | 64,071 |
| 256 | `num_students=3840` | 298,963 | 85,191 |
| 384 | `num_students=5760` | 448,267 | 127,431 |

## Generate instances

```bash
python library/generate.py conference-interview-assignment-scheduling --seeds 1-10 --out instances/
python library/generate.py conference-interview-assignment-scheduling --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
