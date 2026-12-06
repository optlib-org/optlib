# Balanced nurse-to-infant assignment in neonatal intensive care

For one shift, assign each nurse $j$ to one zone $k$ using $z_{j,k}$ and each infant $i$ to one nurse in the infant’s zone $q_i$ using $x_{i,j}$. Balance workloads by minimizing $\sum_{j\in J}L_j^2$, where $L_j=\sum_{i\in I}a_i x_{i,j}$ is the total acuity assigned to nurse $j$. Each nurse may care for at most $c=3$ infants with a combined acuity of at most $u=105$ points.

- Entry: `neonatal-nurse-workload-balance/550551634a63`; class: Covering, partitioning and assignment
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each zone has 10 infants plus a Poisson number with mean 3.8, and each infant's acuity is uniform within a ten-point band chosen by a binomial draw. The staff count comes from a first-fit pass: within each zone, infants in decreasing acuity go to the first nurse who can take them within the limits of three infants and 105 acuity points, and a new nurse is added when none can.
- Reference: Schaus, Régin (2013). [Bound-consistent spread constraint: Application to load balancing in nurse-to-patient assignments](https://link.springer.com/content/pdf/10.1007/s13675-013-0018-8.pdf).
- Defined by: Schaus and Régin (2013), [Bound-consistent spread constraint: Application to load balancing in nurse-to-patient assignments](https://link.springer.com/content/pdf/10.1007/s13675-013-0018-8.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_zones` | size | 3 | 1–24 | Number of physical zones. Each additional zone adds its own infant census and contributes nurses to the shared staff. Three zones matches the paper's ten-instance benchmark series. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 645 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_zones=1` | 77 | 96 |
| 0.5 | `num_zones=2` | 315 | 342 |
| 1 | `num_zones=3` | 698 | 724 |
| 1.5 | `num_zones=4` | 1,230 | 1,244 |
| 2 | `num_zones=6` | 3,020 | 2,972 |
| 3 | `num_zones=9` | 7,019 | 6,794 |
| 4 | `num_zones=12` | 12,202 | 11,708 |
| 6 | `num_zones=18` | 26,511 | 25,195 |
| 8 | `num_zones=24` | 45,376 | 42,889 |
| 12 | `num_zones=36` | 106,524 | 100,293 |
| 16 | `num_zones=48` | 189,658 | 178,086 |
| 24 | `num_zones=72` | 404,250 | 378,277 |

## Generate instances

```bash
python library/generate.py neonatal-nurse-workload-balance --seeds 1-10 --out instances/
python library/generate.py neonatal-nurse-workload-balance --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
