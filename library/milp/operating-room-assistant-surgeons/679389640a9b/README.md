# Operating room planning and scheduling with assistant surgeons

Assignments $x_{i,r,h,p}$ select elective surgeries and reserve nonoverlapping daily slots for an eligible room from $J_i$, the responsible surgeon $\tau_i$ and any assistant from $K_i$, all sharing start time $s_i$. Assistant experience determines duration $t_{i,\ell}$, and schedules respect room closing times $u_{r,h}$ and surgeons’ daily operating limits $a_{k,h}$. The weighted objective rewards surgeries performed and penalizes tardiness, including for deferred cases, and surgeons’ idle time between operations.

- Entry: `operating-room-assistant-surgeons/679389640a9b`; class: Scheduling and timetabling
- Level: Scenario. Instances are built from a simulated application, following its rules. Surgeries join the waiting list until their combined time without an assistant exceeds a target based on room capacity. Each surgery has a random due date, random allowed assistant types and random changes in operating time, its equipment needs decide which rooms it can use, and the workload of each assistant type sets how much staff time there is.
- Reference: Molina-Pariente, Fernandez-Viagas, Framinan (2015). [Integrated Operating Room Planning and Scheduling Problem with Assistant Surgeon Dependent Surgery Durations](https://idus.us.es/bitstreams/5da6dee8-f98a-4315-87fb-9a00e50050b4/download).
- Defined by: Molina-Pariente et al. (2015), [Integrated Operating Room Planning and Scheduling Problem with Assistant Surgeon Dependent Surgery Durations](https://idus.us.es/bitstreams/5da6dee8-f98a-4315-87fb-9a00e50050b4/download). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_days` | size | 1 | 1–8 | Planning days. The published settings are 1, 2 and 5. |
| `num_rooms` | size | 3 | 1–24 | Parallel rooms in the surgical unit. The published settings are 3, 6 and 9. |
| `scenario` | data | 1 | 1–4 | Published objective scenario I through IV. |
| `workload_level` | difficulty | 2 | 1–3 | Selects beta of 0.75, 1.50 or 2.00 in ascending order. Greater workload increases competition for rooms. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 835 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_days=1`, `num_rooms=1` | 79 | 266 |
| 0.5 | `num_days=1`, `num_rooms=2` | 269 | 975 |
| 1 | `num_days=1`, `num_rooms=3` | 619 | 2,311 |
| 1.5 | `num_days=2`, `num_rooms=4` | 5,890 | 23,067 |
| 2 | `num_days=2`, `num_rooms=6` | 12,811 | 50,493 |
| 3 | `num_days=3`, `num_rooms=9` | 71,118 | 282,805 |
| 4 | `num_days=4`, `num_rooms=12` | 277,948 | 1,108,811 |
| 6 | `num_days=6`, `num_rooms=18` | 1,546,833 | 6,181,222 |

## Generate instances

```bash
python library/generate.py operating-room-assistant-surgeons --seeds 1-10 --out instances/
python library/generate.py operating-room-assistant-surgeons --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
