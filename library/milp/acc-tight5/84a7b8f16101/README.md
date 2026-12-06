# Atlantic Coast Conference basketball scheduling

Find a feasible schedule in which each pair of the nine schools in $I$ meets once at each venue. For each date pair $p \in P$, $x_{i,j,p}$ selects four games with school $i$ hosting opponent $j$ on the first date and venues reversed on the second. School requests, rivalry rules, weekend balance, streak limits and February television quotas $\sum_{t \in F} y_{t,k} \ge r_k$ constrain the schedule.

- Entry: `acc-tight5/84a7b8f16101`; class: Scheduling and timetabling
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Every instance has the same nine ACC schools, 18 rounds, mirror pairs, rivalries and scheduling restrictions. Weekday and weekend television scores come from randomly chosen hosts, six February games drawn from a fixed schedule with random audience weights, and further matchups drawn with extra weight for rivals.
- MIPLIB instance: [acc-tight5](https://miplib.zib.de/instance_details_acc-tight5.html)
- Defined by: Nemhauser and Trick (1998), [Scheduling a Major College Basketball Conference](https://www.or.mist.i.u-tokyo.ac.jp/takeda/FreshmanCourse/NemhauserTrick.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `additional_listings` | size | 6 | 0–64 | Number of additional distinct directed, day-specific fixtures in the broadcaster's coverage plan. Changes the television portfolio and score coefficients. Conference membership is fixed by the problem definition. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,104 variables, and the median solve over 3 seeds takes 22.82 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `additional_listings=1` | 1,104 | 2,330 |
| 0.25 | `additional_listings=2` | 1,104 | 2,330 |
| 0.5 | `additional_listings=3` | 1,104 | 2,330 |
| 0.75 | `additional_listings=4` | 1,104 | 2,330 |
| 1 | `additional_listings=6` | 1,104 | 2,330 |
| 1.5 | `additional_listings=9` | 1,104 | 2,330 |
| 2 | `additional_listings=12` | 1,104 | 2,330 |
| 3 | `additional_listings=18` | 1,104 | 2,330 |
| 4 | `additional_listings=24` | 1,104 | 2,330 |
| 6 | `additional_listings=36` | 1,104 | 2,330 |
| 8 | `additional_listings=48` | 1,104 | 2,330 |
| 12 | `additional_listings=72` | 1,104 | 2,330 |

## Generate instances

```bash
python library/generate.py acc-tight5 --seeds 1-10 --out instances/
python library/generate.py acc-tight5 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity 0.8554.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
