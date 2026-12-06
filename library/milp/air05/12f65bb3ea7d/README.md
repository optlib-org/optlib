# Minimum-cost airline crew pairing

Choose crew pairings from the feasible set $P$ to minimize total cost $\sum_{p \in P} c_{p} x_{p}$, where $x_{p}=1$ if pairing $p$ is selected and $x_{p}=0$ otherwise. Each flight leg $f \in F$ must appear in exactly one selected pairing, with $L_{p}$ denoting the flight legs in pairing $p$.

- Entry: `air05/12f65bb3ea7d`; class: Transportation and routing
- Level: Scenario. Instances are built from a simulated application, following its rules. The generator builds a three-day hub-and-spoke timetable with shuffled aircraft assignments and random variation in flight times, then groups the scheduled legs into crew pairings that obey connection, duty, rest and return-to-base rules. A pairing covers the legs its crew flies, and its cost reflects flying time, duty length, time away from base and overnight stays away from base, scaled to five reference cost percentiles.
- MIPLIB instance: [air05](https://miplib.zib.de/instance_details_air05.html)
- Defined by: Yaakoubi et al. (2020), [Machine Learning in Airline Crew Pairing to Construct Initial Clusters for Dynamic Constraint Aggregation](https://arxiv.org/pdf/2010.00134v1). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `aircraft` | size | 4 | 4–192 | Aircraft operating three daily round trips each over three days. |
| `pairings_per_leg` | difficulty | 8 | 2–16 | Distinct randomly sampled alternatives anchored at each leg before pooling. Larger values expand crew connection choices. A leg can also appear in alternatives sampled for other legs. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 596 variables, and the median solve over 3 seeds takes 22.28 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `aircraft=4` | 598 | 72 |
| 1.5 | `aircraft=6` | 891 | 108 |
| 2 | `aircraft=8` | 1,202 | 144 |
| 3 | `aircraft=12` | 1,798 | 216 |
| 4 | `aircraft=16` | 2,395 | 288 |
| 6 | `aircraft=24` | 3,605 | 432 |
| 8 | `aircraft=32` | 4,818 | 576 |
| 12 | `aircraft=48` | 7,235 | 864 |
| 16 | `aircraft=64` | 9,645 | 1,152 |
| 24 | `aircraft=96` | 14,455 | 1,728 |
| 32 | `aircraft=128` | 19,279 | 2,304 |
| 48 | `aircraft=192` | 28,964 | 3,456 |
| 64 | `aircraft=256` | 38,518 | 4,608 |
| 96 | `aircraft=384` | 57,850 | 6,912 |
| 128 | `aircraft=512` | 77,202 | 9,216 |
| 192 | `aircraft=768` | 115,769 | 13,824 |
| 256 | `aircraft=1024` | 154,269 | 18,432 |

## Generate instances

```bash
python library/generate.py air05 --seeds 1-10 --out instances/
python library/generate.py air05 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity 0.958.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
