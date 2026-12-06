# Periodic public transport timetabling

Choose dwell, transfer and turnaround durations $x_{a}$ to minimize passenger and vehicle waiting costs in a repeating train timetable. Running times are fixed, and duration bounds $\ell_{a} \le x_{a} \le u_{a}$ enforce timing windows, including safe train separation. On each fundamental cycle $C_{k}$, the signed, offset-adjusted durations must sum to an integer multiple $T p_{k}$ of the timetable period $T$.

- Entry: `timtab1/21a80681f7be`; class: Transportation and routing
- Level: Scenario. Instances are built from a simulated application, following its rules. Railway lines run through a common hub, with random travel and stopping times, train types and passenger volumes, and sampled transfers between services. The routes give arrivals and departures, shared tracks give safety constraints, and matching terminals and train types give vehicle continuations; passenger volumes and train types set the cost of waiting.
- MIPLIB instance: [timtab1](https://miplib.zib.de/instance_details_timtab1.html)
- Defined by: Liebchen and Möhring (2003), [Information on MIPLIB’s timetab-instances](https://depositonce.tu-berlin.de/bitstreams/2ecba7b9-bc99-4543-8283-281a62344934/download). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `connection_margin` | difficulty | 59 | 0–59 | Additional minutes allowed above the reference wait on designated time-sensitive connections. Smaller margins tighten those intervals. |
| `line_pairs` | size | 11 | 2–132 | Number of bidirectional services, each contributing two directed lines. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 301 variables, and the median solve over 3 seeds takes 26.04 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `line_pairs=2` | 55 | 23 |
| 0.25 | `line_pairs=3` | 77 | 31 |
| 0.5 | `line_pairs=6` | 171 | 71 |
| 0.75 | `line_pairs=8` | 229 | 95 |
| 1 | `line_pairs=11` | 301 | 123 |
| 1.5 | `line_pairs=16` | 453 | 187 |
| 2 | `line_pairs=22` | 623 | 257 |
| 3 | `line_pairs=33` | 923 | 379 |
| 4 | `line_pairs=44` | 1,245 | 513 |
| 6 | `line_pairs=66` | 1,863 | 767 |
| 8 | `line_pairs=88` | 2,485 | 1,023 |
| 12 | `line_pairs=132` | 3,725 | 1,533 |
| 16 | `line_pairs=176` | 4,965 | 2,043 |
| 24 | `line_pairs=264` | 7,449 | 3,065 |
| 32 | `line_pairs=352` | 9,929 | 4,085 |
| 48 | `line_pairs=528` | 14,893 | 6,127 |
| 64 | `line_pairs=704` | 19,857 | 8,169 |
| 96 | `line_pairs=1056` | 29,781 | 12,251 |
| 128 | `line_pairs=1408` | 39,709 | 16,335 |
| 192 | `line_pairs=2112` | 59,561 | 24,501 |
| 256 | `line_pairs=2816` | 79,413 | 32,667 |
| 384 | `line_pairs=4224` | 119,121 | 49,001 |

## Generate instances

```bash
python library/generate.py timtab1 --seeds 1-10 --out instances/
python library/generate.py timtab1 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity 0.8837.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
