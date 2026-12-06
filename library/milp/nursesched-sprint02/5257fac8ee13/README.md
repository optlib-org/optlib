# Nurse rostering with contract rules and shift requests

Choose whether nurse $n\in N$ works shift $s\in S$ on day $d\in D$ using assignments $x_{n,d,s}$ over four weeks. Meet staffing demand $\delta_{d,s}$ exactly with at most one shift per nurse per day. Minimize weighted penalties for assignment totals outside contract limits, stretches of work or rest, weekend schedules, insufficient recovery after nights, unwanted shift patterns and unmet requests $r\in R^{\mathrm{on}}\cup R^{\mathrm{off}}$.

- Entry: `nursesched-sprint02/5257fac8ee13`; class: Scheduling and timetabling
- Level: Scenario. Instances are built from a simulated application, following its rules. For each day of a four-week ward calendar, the generator draws a staffing total and splits it among shifts by the weekday or weekend mix; the nurses assigned to each shift set its coverage. Nurses fall at random under two contracts whose weekend definitions decide which days are scored together, and nurse requests and penalty weights are random.
- MIPLIB instance: [nursesched-sprint02](https://miplib.zib.de/instance_details_nursesched-sprint02.html)
- Defined by: Haspeslagh et al. (2010), [First International Nurse Rostering Competition 2010](https://patat.cs.kuleuven.be/sites/patat.cs.kuleuven.be/files/inrc1/nrpcompetition_description.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `nurses` | size | 4 | 2–80 | Number of nurses sharing the ward workload over four weeks. |
| `request_days` | difficulty | 2 | 1–10 | Distinct dates per nurse carrying day preferences. Higher values add competing preferences. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 4,280 variables, and the median solve over 3 seeds takes 35.74 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `nurses=2` | 2,140 | 1,090 |
| 0.75 | `nurses=3` | 3,208 | 1,563 |
| 1 | `nurses=4` | 4,280 | 2,068 |
| 1.5 | `nurses=6` | 6,420 | 3,046 |
| 2 | `nurses=8` | 8,560 | 4,024 |
| 3 | `nurses=12` | 12,840 | 5,980 |
| 4 | `nurses=16` | 17,120 | 7,936 |
| 6 | `nurses=24` | 25,680 | 11,848 |
| 8 | `nurses=32` | 34,240 | 15,760 |
| 12 | `nurses=48` | 51,360 | 23,584 |
| 16 | `nurses=64` | 68,480 | 31,408 |
| 24 | `nurses=96` | 102,720 | 47,056 |
| 32 | `nurses=128` | 136,960 | 62,704 |
| 48 | `nurses=192` | 205,440 | 94,000 |
| 64 | `nurses=256` | 273,920 | 125,296 |
| 96 | `nurses=384` | 410,880 | 187,888 |

## Generate instances

```bash
python library/generate.py nursesched-sprint02 --seeds 1-10 --out instances/
python library/generate.py nursesched-sprint02 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'unsolved': 2}, crosscheck agree, structural fidelity 0.6656.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
