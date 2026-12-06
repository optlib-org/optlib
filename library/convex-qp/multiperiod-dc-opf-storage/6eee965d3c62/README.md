# Multi-period optimal power flow with storage and generator ramping

Each period $t\in H$, the operator schedules conventional output $p_{t,g}$, renewable output $w_{t,r}$, charging $x_{t,s}$, discharging $y_{t,s}$ and demand curtailment $q_{t,b}$. The schedule minimizes generation, ramping and curtailment costs plus initial storage cost, less a credit for deliverable terminal energy $\eta^{\mathrm{dis}}_{\max H,s}e_{\max H,s}$. Nodal balance, direct current power flow and operating bounds constrain each period, while generator ramp limits and storage energy balance link successive periods.

- Entry: `multiperiod-dc-opf-storage/6eee965d3c62`; class: Energy and utilities
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each district is a copy of a three-bus grid with fixed equipment locations; the districts are connected in a preset pattern, and every other district has solar. Sampled district characteristics set equipment ratings, ramp limits and costs, hourly formulas give demand and solar output, and the mean of two forecasts gives the available wind power.
- Reference: Zimmerman, Murillo-Sánchez (2025). [Matpower Optimal Scheduling Tool (MOST) User’s Manual, Version 1.3.1](https://matpower.org/docs/MOST-manual.pdf).
- Defined by: Zimmerman and Murillo-Sánchez (2025), [Matpower Optimal Scheduling Tool (MOST) User’s Manual, Version 1.3.1](https://matpower.org/docs/MOST-manual.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `districts` | size | 12 | 1–96 | Number of three-bus transmission districts. One district recovers the tutorial equipment layout. |
| `periods` | size | 24 | 2–168 | Number of consecutive hourly dispatch periods. Twelve selects the tutorial horizon. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 6,768 variables, and the median solve over 3 seeds takes 0.17 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `districts=2`, `periods=3` | 138 | 63 |
| 0.25 | `districts=3`, `periods=6` | 420 | 198 |
| 0.5 | `districts=6`, `periods=12` | 1,692 | 792 |
| 0.75 | `districts=9`, `periods=18` | 3,798 | 1,782 |
| 1 | `districts=12`, `periods=24` | 6,768 | 3,168 |
| 1.5 | `districts=18`, `periods=36` | 15,228 | 7,128 |
| 2 | `districts=24`, `periods=48` | 27,072 | 12,672 |
| 3 | `districts=36`, `periods=72` | 60,912 | 28,512 |
| 4 | `districts=48`, `periods=96` | 108,288 | 50,688 |
| 6 | `districts=72`, `periods=144` | 243,648 | 114,048 |
| 8 | `districts=96`, `periods=192` | 433,152 | 202,752 |

## Generate instances

```bash
python library/generate.py multiperiod-dc-opf-storage --seeds 1-10 --out instances/
python library/generate.py multiperiod-dc-opf-storage --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
