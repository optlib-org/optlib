# Cumulative scheduling with minimum total weighted waiting time

Choose an integer start time $s_j$ for each job $j \in J$ to minimize total weighted waiting time $\sum_{j \in J} w_j \delta_j$, where $\delta_j$ measures the delay from release $r_j$ to start $s_j$. Each job runs without interruption for $p_j$ time units and finishes by its deadline $d_j$. The combined demand $c_j$ of jobs running at any time must stay within machine capacity $C$.

- Entry: `csched007/ad4abea3c3ea`; class: Scheduling and timetabling
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The job count sets the capacity of the single machine. Jobs are grouped at random into singles and pairs; each group has a sampled window width, each pair a random split of demand, and each job a duration drawn from its window width. Release dates place each window around a feasible run, and the window's end is the due date.
- MIPLIB instance: [csched007](https://miplib.zib.de/instance_details_csched007.html)
- Defined by: Yunes (2009), [CuSPLIB 1.0: A Library of Single-Machine Cumulative Scheduling Problems](http://moya.bus.miami.edu/~tallys/cusplib/). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_jobs` | size | 24 | 4–400 | Number of individual jobs to schedule. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 875 variables, and the median solve over 3 seeds takes 15.33 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_jobs=4` | 326 | 213 |
| 0.25 | `num_jobs=6` | 410 | 219 |
| 0.5 | `num_jobs=12` | 522 | 237 |
| 0.75 | `num_jobs=18` | 705 | 255 |
| 1 | `num_jobs=24` | 851 | 273 |
| 1.5 | `num_jobs=36` | 1,197 | 309 |
| 2 | `num_jobs=48` | 1,580 | 345 |
| 3 | `num_jobs=72` | 2,404 | 417 |
| 4 | `num_jobs=96` | 3,076 | 489 |
| 6 | `num_jobs=144` | 4,438 | 633 |
| 8 | `num_jobs=192` | 5,843 | 777 |
| 12 | `num_jobs=288` | 8,618 | 1,065 |
| 16 | `num_jobs=384` | 11,405 | 1,353 |
| 24 | `num_jobs=576` | 17,006 | 1,929 |
| 32 | `num_jobs=768` | 22,433 | 2,505 |
| 48 | `num_jobs=1152` | 33,540 | 3,657 |
| 64 | `num_jobs=1536` | 44,816 | 4,809 |
| 96 | `num_jobs=2304` | 67,752 | 7,113 |
| 128 | `num_jobs=3072` | 90,910 | 9,417 |
| 192 | `num_jobs=4608` | 135,521 | 14,025 |
| 256 | `num_jobs=6144` | 180,047 | 18,633 |
| 384 | `num_jobs=9216` | 269,226 | 27,849 |
| 512 | `num_jobs=12288` | 358,482 | 37,065 |

## Generate instances

```bash
python library/generate.py csched007 --seeds 1-10 --out instances/
python library/generate.py csched007 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'trivial': 1, 'medium': 1}, crosscheck agree, structural fidelity 0.9511.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
