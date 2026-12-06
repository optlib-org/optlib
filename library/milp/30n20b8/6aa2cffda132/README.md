# Multi-mode resource leveling with trade shift calendars

For each job $j\in J$, the binary decision $x_{j,m,t}$ selects one mode and start time $(m,t)\in D_j$ that fits the job within one trade shift and finishes it by the deadline $H$. Project-wide staffing levels $w_k$ minimize total hiring cost $\sum_{k\in K}c_kw_k$ while covering each trade’s simultaneous crew demand. Each precedence relation $(i,j)\in A$ requires $f_i\le s_j$.

- Entry: `30n20b8/6aa2cffda132`; class: Scheduling and timetabling
- Level: Scenario. Instances are built from a simulated application, following its rules. Job chains are linked by random forward precedence arcs, each job belongs to one of two trades, and each job has three durations, shorter for larger crews. The deadline is the average length of the earliest-start schedules in the fastest and the slowest modes, and every integer start that lets a job finish within one shift of its trade by the deadline is a candidate.
- MIPLIB instance: [30n20b8](https://miplib.zib.de/instance_details_30n20b8.html)
- Defined by: Coughlan et al. (2010), [A Branch-and-Price Algorithm for Multi-Mode Resource Leveling](https://optimization-online.org/wp-content/uploads/2010/03/2558.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `calendar` | data | 5 | 1–5 | Published calendar configuration C1 through C5. C3 gives complementary trade shifts. |
| `num_jobs` | size | 13 | 10–240 | Number of individual jobs in the plant shutdown. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,471 variables, and the median solve over 3 seeds takes 13.26 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_jobs=10` | 1,035 | 170 |
| 1 | `num_jobs=13` | 1,468 | 198 |
| 1.5 | `num_jobs=20` | 4,014 | 321 |
| 2 | `num_jobs=26` | 5,391 | 350 |
| 3 | `num_jobs=39` | 9,437 | 449 |
| 4 | `num_jobs=52` | 14,080 | 546 |
| 6 | `num_jobs=78` | 22,957 | 707 |
| 8 | `num_jobs=104` | 37,166 | 908 |
| 12 | `num_jobs=156` | 49,558 | 1,122 |
| 16 | `num_jobs=208` | 65,444 | 1,382 |
| 24 | `num_jobs=312` | 112,411 | 1,950 |
| 32 | `num_jobs=416` | 150,453 | 2,470 |
| 48 | `num_jobs=624` | 243,885 | 3,542 |
| 64 | `num_jobs=832` | 348,045 | 4,611 |

## Generate instances

```bash
python library/generate.py 30n20b8 --seeds 1-10 --out instances/
python library/generate.py 30n20b8 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'unsolved': 2}, crosscheck agree, structural fidelity 0.9291.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
