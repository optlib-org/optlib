# Traffic route assignment to minimize congestion

For each car $i \in M$ with multiple proposals, the binary variable $q_{i,j}$ indicates whether it takes route $j \in J_i$ from up to three candidates. The objective minimizes the sum of squared loads on road segments $s \in S$, including fixed traffic $f_s$ from cars with only one route. Selecting zero or multiple routes for a car incurs a quadratic penalty weighted by $\lambda$.

- Entry: `traffic-route-congestion-qubo/30e0d2eee938`; class: Transportation and routing
- Level: Scenario. Instances are built from a simulated application, following its rules. The street network gives each car private pickup and arrival streets joined through shared district roads, and street-chain lengths are random. Each car has its shortest route and two alternatives chosen to maximize the sum of the three pairwise Jaccard distances, with ties broken at random, and shared road segments decide which route choices add to congestion together.
- Reference: Neukart, Dollen, Compostella, Seidel, Yarkoni, Parney (2017). [Traffic flow optimization using a quantum annealer](https://arxiv.org/pdf/1708.01625).
- Defined by: Neukart et al. (2017), [Traffic flow optimization using a quantum annealer](https://arxiv.org/pdf/1708.01625). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `cars_per_district` | difficulty | 12 | 3–12 | Maximum cars sharing a district's direct crossing. Increasing it concentrates demand on the crossings and their neighboring arterials. |
| `num_cars` | size | 12 | 4–3344 | Cars in the assignment interval. The synthetic street network expands with the number of pickup and arrival districts. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 36 variables, and the median solve over 3 seeds takes 13.67 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_cars=4` | 12 | 0 |
| 0.5 | `num_cars=6` | 18 | 0 |
| 0.75 | `num_cars=9` | 27 | 0 |
| 1 | `num_cars=12` | 36 | 0 |
| 1.5 | `num_cars=18` | 54 | 0 |
| 2 | `num_cars=24` | 72 | 0 |
| 3 | `num_cars=36` | 108 | 0 |
| 4 | `num_cars=48` | 144 | 0 |
| 6 | `num_cars=72` | 216 | 0 |
| 8 | `num_cars=96` | 288 | 0 |
| 12 | `num_cars=144` | 432 | 0 |
| 16 | `num_cars=192` | 576 | 0 |
| 24 | `num_cars=288` | 864 | 0 |
| 32 | `num_cars=384` | 1,152 | 0 |
| 48 | `num_cars=576` | 1,728 | 0 |
| 64 | `num_cars=768` | 2,304 | 0 |
| 96 | `num_cars=1152` | 3,456 | 0 |
| 128 | `num_cars=1536` | 4,608 | 0 |
| 192 | `num_cars=2304` | 6,912 | 0 |
| 256 | `num_cars=3072` | 9,216 | 0 |
| 384 | `num_cars=4608` | 13,824 | 0 |
| 512 | `num_cars=6144` | 18,432 | 0 |
| 768 | `num_cars=9216` | 27,648 | 0 |
| 1024 | `num_cars=12288` | 36,864 | 0 |

## Generate instances

```bash
python library/generate.py traffic-route-congestion-qubo --seeds 1-10 --out instances/
python library/generate.py traffic-route-congestion-qubo --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
