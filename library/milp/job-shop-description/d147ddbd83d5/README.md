# Job shop scheduling with minimum makespan

Choose operation start times $s_{a}$ and use $y_{a,b}$ to decide which operation goes first when two jobs need the same machine. Minimize the makespan $C$, the time when the last job finishes. Operations must follow each job’s fixed sequence, and each operation $a$ occupies its assigned machine exclusively for its full processing time $p_{a}$.

- Entry: `job-shop-description/d147ddbd83d5`; class: Scheduling and timetabling
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each job starts with a shuffled sequence of preparation machines, led by machine 0 except in every third job, with preparation times drawn from fixed lists for those machines. Each of six faces then visits up to three distinct machines in random order, with processing times uniform from 1 to 20.
- Reference: Manne (1960). [On the Job-Shop Scheduling Problem](https://doi.org/10.1287/opre.8.2.219). Operations Research 8, 219–223.
- Defined by: [The Job Shop Problem](https://developers.google.com/optimization/scheduling/job_shop). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_jobs` | size | 3 | 2–24 | Number of jobs released to the shop. |
| `num_machines` | size | 2 | 2–24 | Number of distinct processing stations in the shop. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 322 variables, and the median solve over 3 seeds takes 71.77 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_jobs=2`, `num_machines=2` | 127 | 224 |
| 1 | `num_jobs=3`, `num_machines=2` | 322 | 601 |
| 1.5 | `num_jobs=4`, `num_machines=3` | 945 | 1,805 |
| 2 | `num_jobs=6`, `num_machines=4` | 1,892 | 3,653 |
| 3 | `num_jobs=9`, `num_machines=6` | 3,544 | 6,874 |
| 4 | `num_jobs=12`, `num_machines=8` | 5,742 | 11,175 |
| 6 | `num_jobs=18`, `num_machines=12` | 11,768 | 23,001 |
| 8 | `num_jobs=24`, `num_machines=16` | 20,414 | 40,018 |
| 12 | `num_jobs=36`, `num_machines=24` | 47,204 | 92,906 |
| 16 | `num_jobs=48`, `num_machines=32` | 89,657 | 176,928 |
| 24 | `num_jobs=72`, `num_machines=48` | 234,667 | 464,604 |
| 32 | `num_jobs=96`, `num_machines=64` | 483,634 | 959,426 |

## Generate instances

```bash
python library/generate.py job-shop-description --seeds 1-10 --out instances/
python library/generate.py job-shop-description --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
