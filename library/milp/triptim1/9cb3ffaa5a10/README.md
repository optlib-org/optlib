# Minimum fleet trip timetabling

Choose each trip’s departure minute $t_{d,i}$ within its assigned period and the initial vehicle count $y_{d}$ at each terminus to minimize the total fleet $\sum_{d\in D} y_{d}$. Consecutive departures in each direction must be between $L$ and $U$ minutes apart, including across periods. Each departure requires an available vehicle, which can serve the opposite direction after $r_{d}$ minutes of travel and turnaround.

- Entry: `triptim1/9cb3ffaa5a10`; class: Transportation and routing
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Every instance has the same two-terminal line with three departures each way per hour over the chosen number of hours. One duration from 50 to 59 minutes, turnaround included, is drawn for both directions; the minimum gap is 20 minutes minus the chosen slack, and the maximum gap is drawn between 20 minutes plus the slack and 20 minutes plus twice the slack.
- MIPLIB instance: [triptim1](https://miplib.zib.de/instance_details_triptim1.html)
- Defined by: Borndörfer and Liebchen (2007), [When Periodic Timetables are Suboptimal](https://opus4.kobv.de/opus4-zib/files/915/ZR_07_29.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `headway_slack` | difficulty | 16 | 0–20 | Allowed shortening in minutes from the nominal 20-minute gap. Increasing it also expands the permitted upper headway. Zero forces periodic spacing. |
| `num_periods` | size | 12 | 1–192 | Number of hours of continuous service. Each additional hour introduces six individually scheduled trip events and their vehicle requirements. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 3,746 variables, and the median solve over 3 seeds takes 15.81 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_periods=2` | 626 | 272 |
| 0.25 | `num_periods=3` | 938 | 410 |
| 0.5 | `num_periods=6` | 1,874 | 824 |
| 0.75 | `num_periods=9` | 2,810 | 1,238 |
| 1 | `num_periods=12` | 3,746 | 1,652 |
| 1.5 | `num_periods=18` | 5,618 | 2,480 |
| 2 | `num_periods=24` | 7,490 | 3,308 |
| 3 | `num_periods=36` | 11,234 | 4,964 |
| 4 | `num_periods=48` | 14,978 | 6,620 |
| 6 | `num_periods=72` | 22,466 | 9,932 |
| 8 | `num_periods=96` | 29,954 | 13,244 |
| 12 | `num_periods=144` | 44,930 | 19,868 |
| 16 | `num_periods=192` | 59,906 | 26,492 |
| 24 | `num_periods=288` | 89,858 | 39,740 |
| 32 | `num_periods=384` | 119,810 | 52,988 |
| 48 | `num_periods=576` | 179,714 | 79,484 |
| 64 | `num_periods=768` | 239,618 | 105,980 |
| 96 | `num_periods=1152` | 359,426 | 158,972 |

## Generate instances

```bash
python library/generate.py triptim1 --seeds 1-10 --out instances/
python library/generate.py triptim1 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity 0.441.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
