# Electric vehicle charging with fixed profiles

Each vehicle $i \in I$ selects exactly one admissible start slot $\tau \in A_{i}$ by setting $s_{i,\tau}=1$, then charges at constant power $P$ for $L$ consecutive slots. Total demand $d_{t}$ combines residential base load $b_{t}$ with power drawn by charging vehicles. The objective $\min \sum_{t \in T} d_{t}^{2}$ favors schedules that flatten demand over the day.

- Entry: `ev-charging-fixed-profile-scheduling/cb7f95619f47`; class: Energy and utilities
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Every vehicle has the same 81 possible starts, since its fixed four-hour session must fit within the 24-hour horizon. Overnight household demand and the sizes of the morning and evening peaks are random, and the household count scales that curve into the base load.
- Reference: Gan, Topcu, Low (2014). [Distributed Load Balancing with Nonconvex Constraints: A Randomized Algorithm with Application to Electric Vehicle Charging Scheduling](https://arxiv.org/pdf/1401.7604).
- Defined by: Gan et al. (2014), [Distributed Load Balancing with Nonconvex Constraints: A Randomized Algorithm with Application to Electric Vehicle Charging Scheduling](https://arxiv.org/pdf/1401.7604). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_evs` | size | 3 | 1–800 | Number of individually scheduled EVs. |
| `penetration_percent` | data | 240 | 20–240 | Target EVs per 100 households. The generator rounds the implied household count up to a whole household. Figure 5's 20, 40, 60, 80 and 100 EV cases can each use 100 households by setting this percentage equal to the EV count. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 339 variables, and the median solve over 3 seeds takes 35.51 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_evs=1` | 177 | 97 |
| 0.5 | `num_evs=2` | 258 | 98 |
| 1 | `num_evs=3` | 339 | 99 |
| 1.5 | `num_evs=4` | 420 | 100 |
| 2 | `num_evs=6` | 582 | 102 |
| 3 | `num_evs=9` | 825 | 105 |
| 4 | `num_evs=12` | 1,068 | 108 |
| 6 | `num_evs=18` | 1,554 | 114 |
| 8 | `num_evs=24` | 2,040 | 120 |
| 12 | `num_evs=36` | 3,012 | 132 |
| 16 | `num_evs=48` | 3,984 | 144 |
| 24 | `num_evs=72` | 5,928 | 168 |
| 32 | `num_evs=96` | 7,872 | 192 |
| 48 | `num_evs=144` | 11,760 | 240 |
| 64 | `num_evs=192` | 15,648 | 288 |
| 96 | `num_evs=288` | 23,424 | 384 |
| 128 | `num_evs=384` | 31,200 | 480 |
| 192 | `num_evs=576` | 46,752 | 672 |
| 256 | `num_evs=768` | 62,304 | 864 |
| 384 | `num_evs=1152` | 93,408 | 1,248 |
| 512 | `num_evs=1536` | 124,512 | 1,632 |
| 768 | `num_evs=2304` | 186,720 | 2,400 |
| 1024 | `num_evs=3072` | 248,928 | 3,168 |

## Generate instances

```bash
python library/generate.py ev-charging-fixed-profile-scheduling --seeds 1-10 --out instances/
python library/generate.py ev-charging-fixed-profile-scheduling --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
