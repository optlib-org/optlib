# Minimum-cost railway line planning

For each candidate route $r \in R$, choose at most one combination of hourly departures per direction $f \in F$ and coaches per train $c \in C$, setting $x_{r,f,c}=1$ for the chosen option. Minimize the sum of annual operating costs $K_{r,f,c}$ for selected options. On each link $e \in E$, hourly service in each direction must provide between $\ell_e$ and $u_e$ departures and at least $d_e$ coaches.

- Entry: `sp97ar/d236802f8e50`; class: Transportation and routing
- Level: Scenario. Instances are built from a simulated application, following its rules. Stations have random locations and populations along two banks, with track along each bank and crossings at designated hubs. Every link has a shuttle, longer routes are sampled from connected paths, local populations and hubs set demand and service limits, and operating costs reflect route length, stops, frequency and train size, scaled to a reference median.
- MIPLIB instance: [sp97ar](https://miplib.zib.de/instance_details_sp97ar.html)
- Defined by: Bussieck et al. (2003), [A Fast Algorithm for Near Cost Optimal Line Plans](https://depositonce.tu-berlin.de/bitstreams/64553167-c9ed-4d2c-95c4-218b849747b4/download). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `peak_frequency` | data | 2 | 1–3 | Upper endpoint of the common route frequency interval, in trains per hour. |
| `route_choices` | difficulty | 5 | 2–5 | Distinct through itineraries sampled per central link. Larger pools give more overlapping service alternatives. |
| `town_pairs` | size | 16 | 16–256 | Number of successive pairs of station towns along two regional rail corridors. Each pair adds two stations. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 3,024 variables, and the median solve over 3 seeds takes 21.27 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `town_pairs=16` | 3,024 | 324 |
| 1.5 | `town_pairs=24` | 4,620 | 495 |
| 2 | `town_pairs=32` | 6,216 | 666 |
| 3 | `town_pairs=48` | 9,324 | 999 |
| 4 | `town_pairs=64` | 12,432 | 1,332 |
| 6 | `town_pairs=96` | 18,732 | 2,007 |
| 8 | `town_pairs=128` | 25,032 | 2,682 |
| 12 | `town_pairs=192` | 37,548 | 4,023 |
| 16 | `town_pairs=256` | 50,064 | 5,364 |
| 24 | `town_pairs=384` | 75,180 | 8,055 |
| 32 | `town_pairs=512` | 100,296 | 10,746 |
| 48 | `town_pairs=768` | 150,444 | 16,119 |
| 64 | `town_pairs=1024` | 200,592 | 21,492 |
| 96 | `town_pairs=1536` | 300,972 | 32,247 |

## Generate instances

```bash
python library/generate.py sp97ar --seeds 1-10 --out instances/
python library/generate.py sp97ar --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity 0.876.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
