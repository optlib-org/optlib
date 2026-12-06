# Capacitated vehicle routing

Choose travel legs $x_{i,j}$ to form routes that start and end at depot $0$ and visit each customer $i \in C$ exactly once. Minimize total travel cost $\sum_{(i,j) \in A} c_{i,j} x_{i,j}$, where $c_{i,j}$ is the Euclidean distance rounded to the nearest integer. On each route, the sum of customer demands $q_i$ must stay within vehicle capacity $Q$.

- Entry: `capacitated-vehicle-routing/8ef1746928b1`; class: Transportation and routing
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The depot and customers sit at distinct grid points, with customers scattered, clustered or a mix of both, and demands follow the chosen demand rule. Every pair of locations is connected, travel costs are rounded straight-line distances, and the vehicle capacity is the mean customer demand times a sampled target route size, rounded up.
- Reference: Uchoa, Pecin, Pessoa, Poggi, Subramanian, Vidal (2017). [New Benchmark Instances for the Capacitated Vehicle Routing Problem](https://optimization-online.org/wp-content/uploads/2014/10/4597.pdf). European Journal of Operational Research 257, 845–858.
- Defined by: Uchoa et al., [New Benchmark Instances for the Capacitated Vehicle Routing Problem](https://optimization-online.org/wp-content/uploads/2014/10/4597.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `batch_rank` | data | 1 | 1–100 | One-based position in a synthetic 100-instance attribute plan. Use a common seed and increasing ranks in customer-count order when generating a batch. |
| `customer_tens` | size | 5 | 2–100 | Number of groups of ten customers. This scales the delivery population from 20 to 1000 and permits exact half-cluster and 70% splits. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 2,600 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `customer_tens=2` | 440 | 420 |
| 0.75 | `customer_tens=4` | 1,680 | 1,640 |
| 1 | `customer_tens=5` | 2,600 | 2,550 |
| 1.5 | `customer_tens=8` | 6,560 | 6,480 |
| 2 | `customer_tens=10` | 10,200 | 10,100 |
| 3 | `customer_tens=15` | 22,800 | 22,650 |
| 4 | `customer_tens=20` | 40,400 | 40,200 |
| 6 | `customer_tens=30` | 90,600 | 90,300 |
| 8 | `customer_tens=40` | 160,800 | 160,400 |
| 12 | `customer_tens=60` | 361,200 | 360,600 |
| 16 | `customer_tens=80` | 641,600 | 640,800 |
| 24 | `customer_tens=120` | 1,442,400 | 1,441,200 |

## Generate instances

```bash
python library/generate.py capacitated-vehicle-routing --seeds 1-10 --out instances/
python library/generate.py capacitated-vehicle-routing --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
