# Set partitioning for capacitated vehicle routing

Choose routes from a candidate pool $R$ to minimize total travel cost $\sum_{r\in R} c_{r}x_{r}$, where $x_{r}=1$ if route $r$ is selected and $0$ otherwise. Each candidate route starts and ends at the depot and respects vehicle capacity. Each customer $i\in C$ must belong to the stop set $V_{r}$ of exactly one selected route $r$.

- Entry: `eil33-2/b8f26c9d6529`; class: Transportation and routing
- Level: Scenario. Instances are built from a simulated application, following its rules. Customers lie at random in four clusters around a depot, with random demands from 4 to 8. The route pool holds a depot round trip for each customer and tours built from sampled nearby customers whose combined demand fits the vehicle, with stops ordered by cheapest insertion. A tour costs the sum of its Euclidean leg lengths, scaled so that the median tour cost is 266.417.
- MIPLIB instance: [eil33-2](https://miplib.zib.de/instance_details_eil33-2.html)
- Defined by: Munari et al. (2017), [A generalized formulation for vehicle routing problems](https://arxiv.org/pdf/1606.01935). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_customers` | size | 40 | 8–256 | Number of customer locations served from the common depot. |
| `routes_per_customer` | difficulty | 12 | 4–144 | Number of extra route alternatives sampled for each anchor customer, up to the number available in its generation neighborhood. Larger values expand the choice of overlapping routes. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 663 variables, and the median solve over 3 seeds takes 28.76 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_customers=8` | 107 | 8 |
| 0.25 | `num_customers=10` | 146 | 10 |
| 0.5 | `num_customers=20` | 337 | 20 |
| 0.75 | `num_customers=30` | 501 | 30 |
| 1 | `num_customers=40` | 667 | 40 |
| 1.5 | `num_customers=60` | 1,018 | 60 |
| 2 | `num_customers=80` | 1,355 | 80 |
| 3 | `num_customers=120` | 2,020 | 120 |
| 4 | `num_customers=160` | 2,710 | 160 |
| 6 | `num_customers=240` | 4,049 | 240 |
| 8 | `num_customers=320` | 5,428 | 320 |
| 12 | `num_customers=480` | 8,120 | 480 |
| 16 | `num_customers=640` | 10,844 | 640 |
| 24 | `num_customers=960` | 16,269 | 960 |
| 32 | `num_customers=1280` | 21,687 | 1,280 |
| 48 | `num_customers=1920` | 32,545 | 1,920 |
| 64 | `num_customers=2560` | 43,467 | 2,560 |
| 96 | `num_customers=3840` | 65,119 | 3,840 |
| 128 | `num_customers=5120` | 86,786 | 5,120 |
| 192 | `num_customers=7680` | 130,207 | 7,680 |
| 256 | `num_customers=10240` | 173,654 | 10,240 |
| 384 | `num_customers=15360` | 260,409 | 15,360 |

## Generate instances

```bash
python library/generate.py eil33-2 --seeds 1-10 --out instances/
python library/generate.py eil33-2 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.9837.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
