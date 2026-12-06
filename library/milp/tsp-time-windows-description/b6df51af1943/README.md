# Asymmetric traveling salesman problem with time windows

A single vehicle chooses directed legs $x_{i,j}$ to form a tour that starts at the depot, visits each customer in $C$ exactly once and returns to the depot. It minimizes total driving and service time $\sum_{(i,j)\in A} c_{i,j}x_{i,j}$, where $c_{i,j}$ includes service at the origin and driving to the destination. Waiting is allowed so that service at each customer $k\in C$ starts within its window $L_{k}\le t_{k}\le U_{k}$.

- Entry: `tsp-time-windows-description/b6df51af1943`; class: Transportation and routing
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Customers have random locations in four clusters and random service durations, and every pair of stops has a leg in each direction. A leg's time is the service at its origin plus the shortest drive on a directional street grid, and a shuffled tour gives the schedule around which customer time windows are set.
- Reference: López-Ibáñez, Blum, Ohlmann, Thomas (2013). [The Travelling Salesman Problem with Time Windows: Adapting Algorithms from Travel-time to Makespan Optimization](http://iridia.ulb.ac.be/IridiaTrSeries/link/IridiaTr2013-011.pdf).
- Defined by: López-Ibáñez et al. (2013), [The Travelling Salesman Problem with Time Windows: Adapting Algorithms from Travel-time to Makespan Optimization](http://iridia.ulb.ac.be/IridiaTrSeries/link/IridiaTr2013-011.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_customers` | size | 16 | 1–240 | Number of delivery addresses served by one vehicle. |
| `window_margin` | difficulty | 24 | 0–120 | Minutes of appointment flexibility on each side of a planned visit. Increasing this value widens the windows for a fixed seed and customer count. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 306 variables, and the median solve over 3 seeds takes 24.67 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_customers=2` | 12 | 14 |
| 0.25 | `num_customers=4` | 30 | 42 |
| 0.5 | `num_customers=8` | 90 | 146 |
| 0.75 | `num_customers=12` | 182 | 314 |
| 1 | `num_customers=16` | 306 | 546 |
| 1.5 | `num_customers=24` | 650 | 1,202 |
| 2 | `num_customers=32` | 1,122 | 2,114 |
| 3 | `num_customers=48` | 2,450 | 4,706 |
| 4 | `num_customers=64` | 4,290 | 8,322 |
| 6 | `num_customers=96` | 9,506 | 18,626 |
| 8 | `num_customers=128` | 16,770 | 33,026 |
| 12 | `num_customers=192` | 37,442 | 74,114 |
| 16 | `num_customers=256` | 66,306 | 131,586 |

## Generate instances

```bash
python library/generate.py tsp-time-windows-description --seeds 1-10 --out instances/
python library/generate.py tsp-time-windows-description --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
