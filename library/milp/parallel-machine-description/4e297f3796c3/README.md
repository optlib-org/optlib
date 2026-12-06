# Unrelated parallel machine scheduling with sequence-dependent setups

Assign each job $j\in J$ to exactly one machine $m\in M$ and choose its immediate predecessor $i$ using $x_{m,i,j}$ to minimize total weighted completion time $\sum_{j\in J} w_{j}c_{j}$. Each machine handles one job at a time. The duration $q_{m,i,j}$ combines the processing time of $j$ on $m$ with the setup time from $i$ to $j$ on $m$, with zero setup when $i=d$ marks the start of a sequence.

- Entry: `parallel-machine-description/4e297f3796c3`; class: Scheduling and timetabling
- Level: Imitation. Instances copy the structure and statistics of an existing instance, or the problem has no available source. No available source defines this problem; its own problem statement does. Each job has a random material, quantity, residue and weight, and each machine random processing rates per material, a cleaning rate and tooling times per material. A processing time is the quantity divided by the machine's rate for that material, rounded up, and a setup is the time to clean off the predecessor's residue plus a tooling time when the two materials differ.
- Reference: Weng, Lu, Ren (2001). [Unrelated parallel machine scheduling with setup consideration and a total weighted completion time objective](https://doi.org/10.1016/s0925-5273(00)00066-9). International Journal of Production Economics 70, 215–226.
- Defined by: Its own problem statement; no available source defines it.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_jobs` | size | 6 | 1–64 | Number of distinct production jobs to assign and sequence. |
| `num_machines` | size | 2 | 1–16 | Number of available machines. Any machine may remain unused. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 78 variables, and the median solve over 3 seeds takes 13.65 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_jobs=1`, `num_machines=1` | 2 | 4 |
| 0.25 | `num_jobs=2`, `num_machines=1` | 6 | 13 |
| 0.5 | `num_jobs=3`, `num_machines=1` | 12 | 25 |
| 0.75 | `num_jobs=4`, `num_machines=2` | 36 | 46 |
| 1 | `num_jobs=6`, `num_machines=2` | 78 | 92 |
| 1.5 | `num_jobs=9`, `num_machines=3` | 252 | 201 |
| 2 | `num_jobs=12`, `num_machines=4` | 588 | 352 |
| 3 | `num_jobs=18`, `num_machines=6` | 1,962 | 780 |
| 4 | `num_jobs=24`, `num_machines=8` | 4,632 | 1,376 |
| 6 | `num_jobs=36`, `num_machines=12` | 15,588 | 3,072 |
| 8 | `num_jobs=48`, `num_machines=16` | 36,912 | 5,440 |
| 12 | `num_jobs=72`, `num_machines=24` | 124,488 | 12,192 |
| 16 | `num_jobs=96`, `num_machines=32` | 295,008 | 21,632 |
| 24 | `num_jobs=144`, `num_machines=48` | 995,472 | 48,576 |

## Generate instances

```bash
python library/generate.py parallel-machine-description --seeds 1-10 --out instances/
python library/generate.py parallel-machine-description --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
