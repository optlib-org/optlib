# Quarterly physician scheduling for specialty groups

Daily assignments $x_{p,d,a}$ schedule eligible physicians for a specialty group over a quarter, honoring approved leave and fixed shifts. Staffing caps $M_{a,d}$ and same-day incompatibilities $I$ limit assignments. The schedule minimizes total penalty $z$ for staffing below $m_{a,d}$, workload differences beyond $\delta_r$, conditional duty violations, consecutive daytime duty periods outside $[L_r,U_r]$ days, and monthly shift counts outside $[b^{\mathrm{l}}_r,b^{\mathrm{u}}_r]$.

- Entry: `physiciansched3-3/712f4f7f81e4`; class: Scheduling and timetabling
- Level: Scenario. Instances are built from a simulated application, following its rules. Physicians are split at random into service teams, with employment percentages and duty credentials. The credentials and the quarter's duty calendar decide who can cover each shift and whose workloads are compared, employment percentages set monthly shift bounds, and vacation weeks, extra staffing capacity and clinical assignments fixed in advance are random.
- MIPLIB instance: [physiciansched3-3](https://miplib.zib.de/instance_details_physiciansched3-3.html)
- Defined by: Damcı-Kurt et al. (2018), [Improving Physician Schedules by Leveraging Equalization: Cases from Hospitals in U.S.](https://digitalcommons.kennesaw.edu/cgi/viewcontent.cgi?article=5245&context=facpubs). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `entered_fraction` | difficulty | 0.35 | 0.0–0.6 | Fraction of preliminary clinical assignments fixed before optimization. Higher values restrict rescheduling. |
| `physician_count` | size | 6 | 6–288 | Number of physicians. The number of staffed services grows with the roster. |
| `specialty` | data | 0 | 0–2 | 0 hospitalist, 1 radiology, 2 kidney specialist. The latter two use synthetic specialty policies. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 4,324 variables, and the median solve over 3 seeds takes 85.2 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `physician_count=6` | 4,324 | 7,290 |
| 1.5 | `physician_count=9` | 6,242 | 10,457 |
| 2 | `physician_count=12` | 8,220 | 13,521 |
| 3 | `physician_count=18` | 13,086 | 21,273 |
| 4 | `physician_count=24` | 17,824 | 28,820 |
| 6 | `physician_count=36` | 28,628 | 45,053 |
| 8 | `physician_count=48` | 39,880 | 61,370 |
| 12 | `physician_count=72` | 66,184 | 98,396 |
| 16 | `physician_count=96` | 96,736 | 140,027 |
| 24 | `physician_count=144` | 170,584 | 235,448 |
| 32 | `physician_count=192` | 261,424 | 347,568 |
| 48 | `physician_count=288` | 494,080 | 623,500 |
| 64 | `physician_count=384` | 794,704 | 967,628 |

## Generate instances

```bash
python library/generate.py physiciansched3-3 --seeds 1-10 --out instances/
python library/generate.py physiciansched3-3 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity 0.7175.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
