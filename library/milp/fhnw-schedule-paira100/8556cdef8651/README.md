# Continuous-time project selection and scheduling

Choose which projects to select ($x_{j}$) and their continuous start times ($s_{j}$) to maximize total selected value $\sum_{j \in J} w_{j} x_{j}$. Each selected project $j$ must start on or after its release date $r_{j}$, run uninterrupted for $p_{j}$ time units, and finish by its deadline $d_{j}$. The shared resource can handle only one project at a time.

- Entry: `fhnw-schedule-paira100/8556cdef8651`; class: Scheduling and timetabling
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each project has a random duration and release date, and its deadline is the release date plus the duration and a random slack. Project values follow a distribution fitted to the original instance, and the model considers every pair of projects.
- MIPLIB instance: [fhnw-schedule-paira100](https://miplib.zib.de/instance_details_fhnw-schedule-paira100.html)
- Defined by: Kaul et al. (2024), [Single-Machine Scheduling to Minimize the Number of Tardy Jobs with Release Dates](https://arxiv.org/pdf/2408.12967). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `due_factor` | difficulty | 11 | 1–20 | Due-date factor D. Increasing D gives projects more possible slack between earliest completion and deadline. |
| `num_projects` | size | 18 | 2–272 | Number n of competing projects. Every unordered pair shares the resource. |
| `release_factor` | difficulty | 3 | 1–20 | Release-date factor R. Increasing R spreads arrivals over a longer interval at fixed n. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 189 variables, and the median solve over 3 seeds takes 31.86 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_projects=2` | 5 | 6 |
| 0.25 | `num_projects=4` | 14 | 20 |
| 0.5 | `num_projects=9` | 54 | 90 |
| 0.75 | `num_projects=14` | 119 | 210 |
| 1 | `num_projects=18` | 189 | 342 |
| 1.5 | `num_projects=27` | 405 | 756 |
| 2 | `num_projects=36` | 702 | 1,332 |
| 3 | `num_projects=54` | 1,539 | 2,970 |
| 4 | `num_projects=72` | 2,700 | 5,256 |
| 6 | `num_projects=108` | 5,994 | 11,772 |
| 8 | `num_projects=144` | 10,584 | 20,880 |
| 12 | `num_projects=216` | 23,652 | 46,872 |
| 16 | `num_projects=288` | 41,904 | 83,232 |
| 24 | `num_projects=432` | 93,960 | 187,056 |
| 32 | `num_projects=576` | 166,752 | 332,352 |
| 48 | `num_projects=864` | 374,544 | 747,360 |

## Generate instances

```bash
python library/generate.py fhnw-schedule-paira100 --seeds 1-10 --out instances/
python library/generate.py fhnw-schedule-paira100 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.8655.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
