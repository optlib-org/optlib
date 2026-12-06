# Single-machine scheduling with release dates and weighted tardiness

Choose a start time $s_{j}$ for each job $j \in J$ on one machine. Each job starts at or after its release date $r_{j}$ and runs uninterrupted for $p_{j}$ time units without overlapping another job. Minimize total weighted tardiness $\sum_{j \in J} w_{j} t_{j}$, where the tardiness $t_{j}=\max\{0,s_{j}+p_{j}-d_{j}\}$ counts the time units past the due date $d_{j}$, each weighted by $w_{j}$.

- Entry: `single-machine-tardiness-description/f215bb2978f6`; class: Scheduling and timetabling
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each job's processing time and weight are uniform integers from 1 to 10. Release dates and slack times are uniform on ranges scaled by the total processing time, and a job's due date is its release date plus its processing time and slack.
- Reference: Jouglet, Savourey, Carlier, Baptiste (2007). [Dominance-Based Heuristics for One-Machine Total Cost Scheduling Problems](https://hal.science/hal-00155576/document).
- Defined by: Jouglet et al. (2007), [Dominance-Based Heuristics for One-Machine Total Cost Scheduling Problems](https://hal.science/hal-00155576/document). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_jobs` | size | 9 | 2–250 | Number of jobs sharing the machine. |
| `pi1` | difficulty | 0.05 | 0.0–1.5 | Release-window width as a fraction of total processing time. Zero releases every job at the origin. Larger values spread arrivals over a longer interval. |
| `pi2` | difficulty | 0.2 | 0.0–1.0 | Maximum due-date slack as a fraction of total processing time. Smaller values tighten due dates relative to each job's earliest completion. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 63 variables, and the median solve over 3 seeds takes 13.25 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_jobs=2` | 7 | 8 |
| 0.5 | `num_jobs=4` | 18 | 24 |
| 0.75 | `num_jobs=7` | 42 | 63 |
| 1 | `num_jobs=9` | 63 | 99 |
| 1.5 | `num_jobs=14` | 133 | 224 |
| 2 | `num_jobs=18` | 207 | 360 |
| 3 | `num_jobs=27` | 432 | 783 |
| 4 | `num_jobs=36` | 738 | 1,368 |
| 6 | `num_jobs=54` | 1,593 | 3,024 |
| 8 | `num_jobs=72` | 2,772 | 5,328 |
| 12 | `num_jobs=108` | 6,102 | 11,880 |
| 16 | `num_jobs=144` | 10,728 | 21,024 |
| 24 | `num_jobs=216` | 23,868 | 47,088 |
| 32 | `num_jobs=288` | 42,192 | 83,520 |
| 48 | `num_jobs=432` | 94,392 | 187,488 |
| 64 | `num_jobs=576` | 167,328 | 332,928 |
| 96 | `num_jobs=864` | 375,408 | 748,224 |

## Generate instances

```bash
python library/generate.py single-machine-tardiness-description --seeds 1-10 --out instances/
python library/generate.py single-machine-tardiness-description --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
