# Cyclic watch scheduling for a sail training crew

Choose crew assignments $x_{i,t}$ to maximize the common number of watches $k$ per member. Each watch requires two or three members, every pair $(i,j)\in P$ must serve together at least once, and five members have prescribed slots $s_{i}$. Across the repeating cycle, no member may serve consecutive watches or more than twice in any six consecutive watches.

- Entry: `wachplan/8527d54e3695`; class: Scheduling and timetabling
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. For the given crew size, every pair and every triple of members is a candidate for every watch. A seeded coin flip picks one of two roster constructions, and the roster's length sets the number of watches.
- MIPLIB instance: [wachplan](https://miplib.zib.de/instance_details_wachplan.html)
- Defined by: Orlowski (2010), [wachplan.zpl](https://miplib2010.zib.de/contrib/submission2010/sebastian_orlowski/daten_1273137683_Sebastian_Orlowski.txt). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `crew_count` | size | 8 | 7–15 | Number of crew members aboard, in persons. Eight is the submitted trip size. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 3,445 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `crew_count=7` | 1,723 | 955 |
| 1 | `crew_count=8` | 3,445 | 1,637 |
| 1.5 | `crew_count=12` | 20,483 | 6,265 |
| 2 | `crew_count=16` | 87,361 | 19,671 |
| 3 | `crew_count=24` | 667,737 | 98,791 |

## Generate instances

```bash
python library/generate.py wachplan --seeds 1-10 --out instances/
python library/generate.py wachplan --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 1, 'unsolved': 1}, crosscheck agree, structural fidelity 0.8108.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
